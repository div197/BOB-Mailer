"""
BOB Mailer - REST API Server
Break Ordinary Boundaries

Lightweight REST API for BOB Mailer
Uses Python's built-in http.server (no Flask/FastAPI dependency)
"""

from collections import deque
import json
import html
import logging
import re
import secrets
import signal
import threading
import time
import uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote, unquote_plus
from typing import Any
from collections.abc import Callable

from .config import settings
from .exceptions import IdempotencyConflictError, QueueFullError, ValidationError
from .template_artifacts import TemplateArtifact, TemplateArtifactError
from .time_utils import utc_iso

logger = logging.getLogger(__name__)


# =============================================================================
# Response Helpers
# =============================================================================

def json_response(
    data: Any,
    status: int = 200,
    request_id: str | None = None,
) -> tuple[bytes, int, dict[str, str]]:
    """Create JSON response"""
    body = json.dumps(data, default=str).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Content-Length': str(len(body)),
        'X-Powered-By': 'BOB-Mailer/3.0'
    }
    if request_id:
        headers['X-Request-ID'] = request_id
    return body, status, headers


def error_response(
    message: str,
    status: int = 400,
    code: str = None,
    request_id: str | None = None,
) -> tuple[bytes, int, dict[str, str]]:
    """Create error response"""
    data = {
        'success': False,
        'error': {
            'message': message,
            'code': code or f'ERR_{status}'
        }
    }
    return json_response(data, status, request_id=request_id)


def success_response(data: Any = None, message: str = "Success") -> tuple[bytes, int, dict[str, str]]:
    """Create success response"""
    response = {
        'success': True,
        'message': message
    }
    if data is not None:
        response['data'] = data
    return json_response(response, 200)


class RequestError(Exception):
    """Safe client-facing request failure."""

    def __init__(self, message: str, status: int, code: str):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


# =============================================================================
# Router
# =============================================================================

class Router:
    """Simple URL router"""

    def __init__(self):
        self.routes: dict[str, dict[str, Callable]] = {}

    def add_route(self, method: str, path: str, handler: Callable):
        """Add route"""
        # Convert path params to regex
        pattern = re.sub(r':(\w+)', r'(?P<\1>[^/]+)', path)
        pattern = f'^{pattern}$'

        if pattern not in self.routes:
            self.routes[pattern] = {}
        self.routes[pattern][method.upper()] = handler

    def get(self, path: str):
        """Decorator for GET routes"""
        def decorator(func):
            self.add_route('GET', path, func)
            return func
        return decorator

    def post(self, path: str):
        """Decorator for POST routes"""
        def decorator(func):
            self.add_route('POST', path, func)
            return func
        return decorator

    def put(self, path: str):
        """Decorator for PUT routes"""
        def decorator(func):
            self.add_route('PUT', path, func)
            return func
        return decorator

    def delete(self, path: str):
        """Decorator for DELETE routes"""
        def decorator(func):
            self.add_route('DELETE', path, func)
            return func
        return decorator

    def match(self, method: str, path: str) -> tuple[Callable | None, dict[str, str]]:
        """Match route and extract params"""
        for pattern, methods in self.routes.items():
            match = re.match(pattern, path)
            if match:
                handler = methods.get(method.upper())
                if handler:
                    return handler, match.groupdict()
                elif method.upper() == 'OPTIONS':
                    # Return allowed methods for CORS
                    return None, {'allowed': ','.join(methods.keys())}
        return None, {}


# =============================================================================
# Request Context
# =============================================================================

class Request:
    """Request context"""

    def __init__(self, handler: BaseHTTPRequestHandler):
        self.method = handler.command
        self.path = urlparse(handler.path).path
        self.query = parse_qs(urlparse(handler.path).query)
        self.headers = dict(handler.headers)
        request_id = self.get_header('X-Request-ID')
        self.request_id = request_id if request_id and re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', request_id) else str(uuid.uuid4())

        # Read body
        try:
            content_length = int(handler.headers.get('Content-Length', 0))
        except (TypeError, ValueError) as exc:
            raise RequestError('Invalid Content-Length', 400, 'INVALID_CONTENT_LENGTH') from exc
        if content_length < 0:
            raise RequestError('Invalid Content-Length', 400, 'INVALID_CONTENT_LENGTH')
        if content_length > settings.api_max_body_bytes:
            raise RequestError('Request body exceeds configured limit', 413, 'BODY_TOO_LARGE')
        self.raw_body = handler.rfile.read(content_length) if content_length > 0 else b''

        # Parse JSON body (keep standard non-JSON form-urlencoded bodies like RFC 8058 intact)
        self._json = None
        self.json_error: str | None = None
        content_type = self.get_header('Content-Type', '').lower()
        if self.raw_body and 'application/json' in content_type:
            try:
                self._json = json.loads(self.raw_body.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self.json_error = str(exc)
        elif self.raw_body and 'application/x-www-form-urlencoded' in content_type:
            try:
                decoded = self.raw_body.decode('utf-8')
                if decoded.startswith('data='):
                    self._json = json.loads(unquote_plus(decoded.split('=', 1)[1]))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self.json_error = str(exc)

    @property
    def json(self) -> dict | None:
        """Get JSON body"""
        return self._json

    def get_param(self, name: str, default: Any = None) -> Any:
        """Get query parameter"""
        values = self.query.get(name, [])
        return values[0] if values else default

    def get_header(self, name: str, default: Any = None) -> Any:
        """Read a request header case-insensitively."""
        wanted = name.lower()
        for key, value in self.headers.items():
            if key.lower() == wanted:
                return value
        return default


# =============================================================================
# API Handler
# =============================================================================

# Global router
router = Router()


class _APIRateLimiter:
    """In-memory per-client 60-second sliding-window API rate limiter."""

    def __init__(self):
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit_per_minute: int) -> bool:
        if limit_per_minute <= 0:
            return True
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit_per_minute:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


api_rate_limiter = _APIRateLimiter()


class BOBAPIHandler(BaseHTTPRequestHandler):
    """BOB Mailer API request handler"""

    server_version = 'BOB-Mailer/3.0'

    PUBLIC_PATHS = {
        '/api/health/live',
        '/api/health/ready',
        '/api/version',
        '/api/openapi.json',
    }
    SIGNED_WEBHOOK_PATHS = {'/api/webhooks/zeptomail'}

    def setup(self):
        self.timeout = max(1.0, float(settings.api_request_timeout))
        super().setup()

    def do_GET(self):
        self._handle_request()

    def do_POST(self):
        self._handle_request()

    def do_PUT(self):
        self._handle_request()

    def do_DELETE(self):
        self._handle_request()

    def do_OPTIONS(self):
        """Handle CORS preflight"""
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _handle_request(self):
        """Handle incoming request"""
        request = None
        try:
            request = Request(self)

            if request.json_error:
                body, status, headers = error_response(
                    'Malformed JSON request body', 400, 'MALFORMED_JSON', request.request_id
                )
                self._write_response(body, status, headers, request)
                return

            if not self._rate_limit_ok(request):
                body, status, headers = error_response(
                    'API rate limit exceeded', 429, 'RATE_LIMITED', request.request_id
                )
                headers['Retry-After'] = '60'
                self._write_response(body, status, headers, request)
                return

            authorized, auth_status, auth_code = self._authorize(request)
            if not authorized:
                body, status, headers = error_response(
                    'Authentication required' if auth_status == 401 else 'API authentication is not configured',
                    auth_status,
                    auth_code,
                    request.request_id,
                )
                self._write_response(body, status, headers, request)
                return

            # Match route
            handler, params = router.match(request.method, request.path)

            if handler:
                # Call handler
                result = handler(request, **params)

                if isinstance(result, tuple):
                    body, status, headers = result
                else:
                    body, status, headers = json_response(result)
                self._write_response(body, status, headers, request)
            else:
                # Not found
                body, status, headers = error_response('Not found', 404, 'NOT_FOUND', request.request_id)
                self._write_response(body, status, headers, request)

        except RequestError as exc:
            request_id = request.request_id if request else str(uuid.uuid4())
            body, status, headers = error_response(exc.message, exc.status, exc.code, request_id)
            self._write_response(body, status, headers, request)
        except Exception:
            logger.exception("API request failed")
            request_id = request.request_id if request else str(uuid.uuid4())
            body, status, headers = error_response(
                'Request could not be processed', 500, 'INTERNAL_ERROR', request_id
            )
            self._write_response(body, status, headers, request)

    def _rate_limit_ok(self, request: Request) -> bool:
        """Apply per-client API rate limiting while exempting probes and signed webhooks."""
        if (
            request.path in self.PUBLIC_PATHS
            or request.path in self.SIGNED_WEBHOOK_PATHS
            or request.path.startswith('/api/unsubscribe/')
        ):
            return True
        client_key = self.client_address[0] if self.client_address else 'local'
        return api_rate_limiter.allow(client_key, settings.api_rate_limit_per_minute)

    def _authorize(self, request: Request) -> tuple[bool, int, str]:
        """Authorize API routes without weakening signed webhook or RFC 8058 ingress."""
        if (
            request.path in self.PUBLIC_PATHS
            or request.path in self.SIGNED_WEBHOOK_PATHS
            or request.path.startswith('/api/unsubscribe/')
        ):
            return True, 200, ''
        if not settings.api_auth_required:
            return True, 200, ''

        configured = settings.api_auth_token.strip()
        if not configured:
            return False, 503, 'AUTH_NOT_CONFIGURED'

        authorization = request.get_header('Authorization', '')
        supplied = authorization[7:].strip() if authorization.lower().startswith('bearer ') else ''
        supplied = supplied or request.get_header('X-API-Key', '')
        if supplied and secrets.compare_digest(supplied, configured):
            return True, 200, ''
        return False, 401, 'UNAUTHORIZED'

    def _write_response(
        self,
        body: bytes,
        status: int,
        headers: dict[str, str],
        request: Request | None = None,
    ):
        self.send_response(status)
        self._send_cors_headers()
        if request and 'X-Request-ID' not in headers:
            headers = {**headers, 'X-Request-ID': request.request_id}
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)
        try:
            from .health import get_metrics
            get_metrics().increment(
                "api_requests_total",
                labels={
                    "method": request.method if request else self.command,
                    "status": str(status),
                },
            )
        except Exception:
            pass

    def _send_cors_headers(self):
        """Send allowlisted CORS headers."""
        origin = self.headers.get('Origin')
        allowed = {
            value.strip() for value in settings.api_cors_origins.split(',') if value.strip()
        }
        if origin and origin in allowed:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key, Idempotency-Key')

    def log_message(self, format, *args):
        """Log request"""
        logger.info(f"{self.address_string()} - {args[0]}")


# =============================================================================
# API Routes
# =============================================================================

# Health & Info
@router.get('/api/health')
def health_check(request: Request):
    """Health check endpoint"""
    try:
        from .health import get_health_monitor
        monitor = get_health_monitor()
        health = monitor.check_health(detailed=request.get_param('detailed') == 'true')
        status = 503 if health.status.value == 'unhealthy' else 200
        return json_response(health.to_dict(), status)
    except Exception:
        logger.exception("Health check failed")
        return json_response({'status': 'unhealthy', 'timestamp': utc_iso()}, 503)


@router.get('/api/health/live')
def liveness_check(request: Request):
    """Kubernetes liveness probe"""
    return json_response({'status': 'ok'})


@router.get('/api/health/ready')
def readiness_check(request: Request):
    """Kubernetes readiness probe"""
    try:
        from .health import get_health_monitor
        monitor = get_health_monitor()
        result = monitor.readiness_check()
        status = 200 if result['ready'] else 503
        return json_response(result, status)
    except Exception:
        logger.exception("Readiness check failed")
        return json_response({'ready': False, 'status': 'unhealthy', 'error': 'readiness_check_failed'}, 503)


@router.get('/api/version')
def version_info(request: Request):
    """Version information"""
    from . import __version__, __codename__
    return success_response({
        'version': __version__,
        'codename': __codename__,
        'name': 'BOB Mailer',
        'philosophy': 'Nishkaam Karma Yoga'
    })


def build_openapi_spec() -> dict[str, Any]:
    """Build the machine-readable OpenAPI 3.1.0 specification dictionary."""
    from . import __version__
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "BOB Mailer API",
            "version": __version__,
            "description": (
                "Local-first, agent-first transactional email delivery API with durable SQLite "
                "queueing, Idempotency-Key deduplication, immutable Template Artifact v1 provenance, "
                "dead-letter replay, signed webhook outbox, campaigns, analytics, and Prometheus metrics."
            ),
        },
        "components": {
            "securitySchemes": {
                "BearerAuth": {"type": "http", "scheme": "bearer"},
                "ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
            }
        },
        "security": [{"BearerAuth": []}, {"ApiKeyAuth": []}],
        "paths": {
            "/api/health/live": {"get": {"summary": "Public liveness probe", "security": []}},
            "/api/health/ready": {"get": {"summary": "Public readiness probe", "security": []}},
            "/api/health": {"get": {"summary": "Authenticated detailed health report"}},
            "/api/version": {"get": {"summary": "Public version metadata", "security": []}},
            "/api/openapi.json": {"get": {"summary": "OpenAPI 3.1 specification", "security": []}},
            "/api/send": {"post": {"summary": "Immediate provider submission"}},
            "/api/send/batch": {"post": {"summary": "Immediate batch provider submission"}},
            "/api/queue/enqueue": {
                "post": {
                    "summary": "Persist an email job into the durable queue",
                    "parameters": [
                        {
                            "name": "Idempotency-Key",
                            "in": "header",
                            "required": False,
                            "schema": {"type": "string", "maxLength": 128},
                            "description": "Deduplicates retries with identical payload; returns 409 on payload conflict.",
                        }
                    ],
                }
            },
            "/api/queue/stats": {"get": {"summary": "Queue counts and recent submission rate"}},
            "/api/queue/jobs": {"get": {"summary": "List queued jobs with status/limit/offset"}},
            "/api/queue/jobs/{job_id}": {
                "get": {"summary": "Inspect one queued job including artifact provenance"},
                "delete": {"summary": "Cancel a pending or scheduled job"},
            },
            "/api/queue/jobs/{job_id}/events": {"get": {"summary": "Inspect ordered per-job lifecycle timeline"}},
            "/api/queue/jobs/{job_id}/retry": {"post": {"summary": "Replay a permanently failed (DLQ) job"}},
            "/api/queue/dlq": {"get": {"summary": "List permanently failed (dead-letter) jobs"}},
            "/api/analytics": {"get": {"summary": "Aggregated delivery and engagement metrics"}},
            "/api/campaigns": {
                "get": {"summary": "List campaigns"},
                "post": {"summary": "Create a draft campaign"},
            },
            "/api/campaigns/{campaign_id}": {
                "get": {"summary": "Inspect campaign state and metrics"},
                "delete": {"summary": "Delete a non-running campaign"},
            },
            "/api/campaigns/{campaign_id}/start": {"post": {"summary": "Start a draft/scheduled campaign"}},
            "/api/campaigns/{campaign_id}/pause": {"post": {"summary": "Pause a running campaign"}},
            "/api/campaigns/{campaign_id}/resume": {"post": {"summary": "Resume a paused campaign"}},
            "/api/webhooks/zeptomail": {
                "post": {
                    "summary": "Signed ZeptoMail webhook ingress (producer-signature HMAC-SHA256)",
                    "security": [],
                }
            },
            "/api/webhooks/outbox": {"get": {"summary": "Durable webhook callback outbox status counts"}},
            "/api/artifacts": {
                "get": {"summary": "List published immutable Template Artifact v1 revisions"},
                "post": {"summary": "Publish a new immutable Template Artifact v1 revision"},
            },
            "/api/artifacts/{artifact_id}": {
                "get": {"summary": "Inspect latest or specific immutable Template Artifact v1 revision"},
            },
            "/api/unsubscribe/{token}": {
                "post": {
                    "summary": "Public RFC 8058 one-click unsubscribe endpoint (HMAC-signed token)",
                    "security": [],
                }
            },
            "/api/metrics": {"get": {"summary": "Prometheus text exposition metrics"}},
        },
    }


@router.get('/api/openapi.json')
def openapi_spec(request: Request):
    """Machine-readable OpenAPI 3.1.0 contract for agents and SDK generators."""
    return json_response(build_openapi_spec(), 200)


# Email Sending
@router.post('/api/send')
def send_email(request: Request):
    """Send email immediately"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)

    required = ['to', 'subject']
    for field in required:
        if field not in data:
            return error_response(f'Missing required field: {field}', 400)

    if 'html' not in data and 'text' not in data:
        return error_response('Either html or text content required', 400)

    try:
        from .providers import get_provider
        from .exceptions import ValidationError

        mailer = get_provider()
        result = mailer.send(
            to=data['to'],
            subject=data['subject'],
            html=data.get('html') or f"<p>{html.escape(str(data.get('text', '')))}</p>",
            text=data.get('text'),
            from_email=data.get('from_email'),
            from_name=data.get('from_name'),
            cc=data.get('cc'),
            bcc=data.get('bcc'),
            reply_to=data.get('reply_to'),
            attachments=data.get('attachments'),
            client_reference=data.get('client_reference'),
            track_clicks=data.get('track_clicks', True),
            track_opens=data.get('track_opens', True)
        )

        if result['success']:
            return success_response({
                'request_id': result.get('request_id'),
                'status_code': result['status_code']
            }, 'Email sent successfully')
        else:
            return error_response(result['message'], 400, 'SEND_FAILED')

    except ValidationError as exc:
        return error_response(exc.message, 400, 'INVALID_EMAIL_REQUEST')
    except ValueError:
        return error_response('Email provider is not configured', 503, 'PROVIDER_NOT_CONFIGURED')
    except Exception:
        logger.exception("Immediate email send failed")
        return error_response('Email could not be sent', 502, 'SEND_FAILED')


@router.post('/api/send/batch')
def send_batch(request: Request):
    """Send batch emails"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)

    recipients = data.get('recipients', [])
    if not recipients:
        return error_response('Recipients list required', 400)

    # Get shared subject/content or per-recipient
    shared_subject = data.get('subject', '')
    shared_html = data.get('html', '')
    shared_text = data.get('text')

    try:
        from .providers import get_provider

        mailer = get_provider()

        # Build emails list for send_batch
        # Recipients can be strings or dicts with personalization
        emails = []
        for recipient in recipients:
            if isinstance(recipient, str):
                # Simple email string
                emails.append({
                    'to': recipient,
                    'subject': shared_subject,
                    'html': shared_html,
                    'text': shared_text
                })
            elif isinstance(recipient, dict):
                # Dict with possible personalization
                email_addr = recipient.get('email') or recipient.get('to')
                emails.append({
                    'to': email_addr,
                    'subject': recipient.get('subject', shared_subject),
                    'html': recipient.get('html', shared_html),
                    'text': recipient.get('text', shared_text)
                })

        results = mailer.send_batch(emails=emails)

        return success_response({
            'total': len(results),
            'successful': sum(1 for r in results if r.get('success')),
            'failed': sum(1 for r in results if not r.get('success')),
            'results': results
        })

    except ValidationError as exc:
        return error_response(exc.message, 400, 'INVALID_EMAIL_REQUEST')
    except ValueError:
        return error_response('Email provider is not configured', 503, 'PROVIDER_NOT_CONFIGURED')
    except Exception:
        logger.exception("Batch email send failed")
        return error_response('Batch email could not be sent', 502, 'SEND_FAILED')


# Queue Operations
@router.post('/api/queue/enqueue')
def enqueue_email(request: Request):
    """Add email to queue"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)
    for field in ('to', 'subject'):
        if field not in data:
            return error_response(f'Missing required field: {field}', 400, 'MISSING_FIELD')
    if not data.get('html') and not data.get('text'):
        return error_response('Either html or text content required', 400, 'MISSING_CONTENT')

    try:
        from .queue import get_queue

        queue = get_queue()
        metadata = dict(data.get('metadata') or {})
        metadata.setdefault('http_request_id', request.request_id)
        get_header = getattr(request, 'get_header', None)
        idempotency_key = (get_header('Idempotency-Key') if callable(get_header) else None) or data.get('idempotency_key')

        job = queue.enqueue(
            to=data['to'],
            subject=data['subject'],
            html=data.get('html') or f"<p>{html.escape(str(data.get('text', '')))}</p>",
            text=data.get('text'),
            priority=data.get('priority', 5),
            scheduled_at=data.get('scheduled_at'),
            cc=data.get('cc'),
            bcc=data.get('bcc'),
            from_email=data.get('from_email'),
            from_name=data.get('from_name'),
            reply_to=data.get('reply_to'),
            attachments=data.get('attachments'),
            template=data.get('template'),
            template_data=data.get('template_data'),
            template_artifact_id=data.get('template_artifact_id'),
            template_artifact_revision=data.get('template_artifact_revision'),
            template_artifact_sha256=data.get('template_artifact_sha256'),
            track_clicks=data.get('track_clicks', True),
            track_opens=data.get('track_opens', True),
            client_reference=data.get('client_reference'),
            tags=data.get('tags'),
            metadata=metadata,
            idempotency_key=idempotency_key,
        )
        replayed = bool(getattr(job, '_idempotent_replayed', False))

        if not replayed:
            try:
                from .audit import AuditAction, get_audit_logger_for_db
                get_audit_logger_for_db(queue.db.db_path).log_queue_operation(
                    AuditAction.QUEUE_ENQUEUE,
                    job.id,
                    f"Enqueued email job {job.id[:8]} via API",
                    request_id=request.request_id,
                    recipient_count=len(job.to),
                    template_artifact_id=job.template_artifact_id,
                )
            except Exception:
                pass

        body, status_code, headers = success_response({
            'job_id': job.id,
            'status': job.status,
            'idempotent_replayed': replayed,
            'template_artifact_id': job.template_artifact_id,
            'template_artifact_revision': job.template_artifact_revision,
            'template_artifact_sha256': job.template_artifact_sha256,
        }, 'Email already queued (idempotent replay)' if replayed else 'Email queued successfully')
        if replayed:
            headers['X-Idempotent-Replayed'] = 'true'
        return body, status_code, headers

    except IdempotencyConflictError as exc:
        return error_response(exc.message, 409, 'IDEMPOTENCY_CONFLICT')
    except QueueFullError as exc:
        return error_response(exc.message, 503, 'QUEUE_FULL')
    except ValidationError as exc:
        return error_response(exc.message, 400, 'INVALID_QUEUE_REQUEST')
    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc), 400, 'INVALID_QUEUE_REQUEST')
    except Exception:
        logger.exception("Queue enqueue failed")
        return error_response('Email could not be queued', 500, 'QUEUE_ERROR')


@router.get('/api/queue/stats')
def queue_stats(request: Request):
    """Get queue statistics"""
    try:
        from .queue import get_queue

        queue = get_queue()
        stats = queue.stats()

        return success_response(stats)

    except Exception:
        logger.exception("Queue statistics failed")
        return error_response('Queue statistics unavailable', 500, 'QUEUE_ERROR')


@router.get('/api/queue/jobs')
def list_jobs(request: Request):
    """List queue jobs"""
    try:
        from .queue import get_queue

        queue = get_queue()
        status = request.get_param('status')
        limit = max(1, min(500, int(request.get_param('limit', 50))))
        offset = max(0, int(request.get_param('offset', 0)))

        jobs = queue.get_jobs(status=status, limit=limit, offset=offset)

        return success_response({
            'jobs': [
                {
                    'id': j.id,
                    'to': j.to,
                    'subject': j.subject,
                    'status': j.status,
                    'priority': j.priority,
                    'template_artifact_id': j.template_artifact_id,
                    'template_artifact_revision': j.template_artifact_revision,
                    'template_artifact_sha256': j.template_artifact_sha256,
                    'created_at': j.created_at
                }
                for j in jobs
            ],
            'total': len(jobs)
        })

    except (TypeError, ValueError):
        return error_response('Invalid queue list parameters', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("Queue listing failed")
        return error_response('Queue jobs unavailable', 500, 'QUEUE_ERROR')


@router.get('/api/queue/jobs/:job_id')
def get_job(request: Request, job_id: str):
    """Get job details"""
    try:
        from .queue import get_queue

        queue = get_queue()
        job = queue.get_job(job_id)

        if not job:
            return error_response('Job not found', 404, 'NOT_FOUND')

        return success_response({
            'id': job.id,
            'to': job.to,
            'subject': job.subject,
            'status': job.status,
            'priority': job.priority,
            'retries': job.retries,
            'max_retries': job.max_retries,
            'created_at': job.created_at,
            'started_at': job.started_at,
            'submitted_at': job.submitted_at,
            'completed_at': job.completed_at,
            'error': job.error,
            'request_id': job.request_id,
            'template_artifact_id': job.template_artifact_id,
            'template_artifact_revision': job.template_artifact_revision,
            'template_artifact_sha256': job.template_artifact_sha256,
        })

    except Exception:
        logger.exception("Queue job lookup failed")
        return error_response('Queue job unavailable', 500, 'QUEUE_ERROR')


@router.get('/api/queue/jobs/:job_id/events')
def get_job_events(request: Request, job_id: str):
    """Get ordered lifecycle events for a job."""
    try:
        from .queue import get_queue

        queue = get_queue()
        job = queue.get_job(job_id)
        if not job:
            return error_response('Job not found', 404, 'NOT_FOUND')
        events = queue.get_job_events(job_id)
        return success_response({
            'job_id': job_id,
            'events': [
                {
                    'id': e.id,
                    'event_type': e.event_type,
                    'timestamp': e.timestamp,
                    'recipient': e.recipient,
                    'metadata': e.metadata or {},
                }
                for e in events
            ],
            'total': len(events),
        })
    except Exception:
        logger.exception("Job timeline lookup failed")
        return error_response('Job events unavailable', 500, 'QUEUE_ERROR')


@router.get('/api/queue/dlq')
def list_dead_letter_jobs(request: Request):
    """List permanently failed (dead-letter) jobs."""
    try:
        from .queue import get_queue

        queue = get_queue()
        limit = max(1, min(500, int(request.get_param('limit', 50))))
        offset = max(0, int(request.get_param('offset', 0)))
        jobs = queue.list_dead_letter(limit=limit, offset=offset)
        return success_response({
            'jobs': [
                {
                    'id': j.id,
                    'to': j.to,
                    'subject': j.subject,
                    'retries': j.retries,
                    'max_retries': j.max_retries,
                    'error': j.error,
                    'created_at': j.created_at,
                    'completed_at': j.completed_at,
                }
                for j in jobs
            ],
            'total': len(jobs),
        })
    except (TypeError, ValueError):
        return error_response('Invalid DLQ parameters', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("DLQ listing failed")
        return error_response('DLQ unavailable', 500, 'QUEUE_ERROR')


@router.post('/api/queue/jobs/:job_id/retry')
def retry_dead_letter_job(request: Request, job_id: str):
    """Replay a permanently failed job back into the pending queue."""
    try:
        from .queue import get_queue

        queue = get_queue()
        job = queue.replay_dead_letter(job_id)
        if not job:
            return error_response('Job not found', 404, 'NOT_FOUND')
        return success_response({
            'job_id': job.id,
            'status': job.status,
            'retries': job.retries,
        }, 'Dead-letter job replayed to pending')
    except ValidationError as exc:
        return error_response(exc.message, 400, 'INVALID_JOB_STATE')
    except Exception:
        logger.exception("DLQ replay failed")
        return error_response('Job could not be replayed', 500, 'QUEUE_ERROR')


@router.delete('/api/queue/jobs/:job_id')
def cancel_job(request: Request, job_id: str):
    """Cancel a job"""
    try:
        from .queue import get_queue

        queue = get_queue()
        if queue.cancel(job_id):
            return success_response(message='Job cancelled')
        else:
            return error_response('Could not cancel job', 400)

    except Exception:
        logger.exception("Queue cancellation failed")
        return error_response('Queue job could not be cancelled', 500, 'QUEUE_ERROR')


# Analytics
@router.get('/api/analytics')
def get_analytics(request: Request):
    """Get analytics summary"""
    try:
        from .analytics import get_analytics

        analytics = get_analytics()
        days = max(0, min(3650, int(request.get_param('days', 7))))
        metrics = analytics.get_metrics(days=days)

        return success_response({
            'period_days': days,
            'total_sent': metrics.total_sent,
            'total_delivered': metrics.total_delivered,
            'total_opened': metrics.total_opened,
            'total_clicked': metrics.total_clicked,
            'total_bounced': metrics.total_bounced,
            'delivery_rate': metrics.delivery_rate,
            'open_rate': metrics.open_rate,
            'click_rate': metrics.click_rate,
            'bounce_rate': metrics.bounce_rate
        })

    except (TypeError, ValueError):
        return error_response('Invalid analytics period', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("Analytics lookup failed")
        return error_response('Analytics unavailable', 500, 'ANALYTICS_ERROR')


# Campaigns
@router.get('/api/campaigns')
def list_campaigns(request: Request):
    """List campaigns"""
    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        limit = max(1, min(500, int(request.get_param('limit', 50))))
        offset = max(0, int(request.get_param('offset', 0)))
        campaigns = manager.list(limit=limit, offset=offset)

        return success_response({
            'campaigns': [c.to_dict() for c in campaigns],
            'total': len(campaigns)
        })

    except (TypeError, ValueError):
        return error_response('Invalid campaign list parameters', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("Campaign listing failed")
        return error_response('Campaigns unavailable', 500, 'CAMPAIGN_ERROR')


@router.post('/api/campaigns')
def create_campaign(request: Request):
    """Create new campaign"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)
    for field in ('name', 'subject', 'html_content'):
        if not data.get(field):
            return error_response(f'Missing required field: {field}', 400, 'MISSING_FIELD')

    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        campaign = manager.create(
            name=data['name'],
            subject=data['subject'],
            html_content=data['html_content'],
            text_content=data.get('text_content'),
            recipients=data.get('recipients', []),
            from_email=data.get('from_email'),
            from_name=data.get('from_name'),
            reply_to=data.get('reply_to'),
            segment_id=data.get('segment_id'),
            scheduled_at=data.get('scheduled_at'),
            send_window_start=data.get('send_window_start'),
            send_window_end=data.get('send_window_end'),
            timezone=data.get('timezone', 'UTC'),
            is_ab_test=data.get('is_ab_test', False),
            winner_criteria=data.get('winner_criteria', 'open_rate'),
            auto_select_winner=data.get('auto_select_winner', True),
            test_duration_hours=data.get('test_duration_hours', 24),
            test_percentage=data.get('test_percentage', 20.0),
            track_opens=data.get('track_opens', True),
            track_clicks=data.get('track_clicks', True),
            client_reference=data.get('client_reference'),
            tags=data.get('tags', []),
            metadata=data.get('metadata', {}),
        )

        return success_response(campaign.to_dict(), 'Campaign created')

    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc), 400, 'INVALID_CAMPAIGN')
    except Exception:
        logger.exception("Campaign creation failed")
        return error_response('Campaign could not be created', 500, 'CAMPAIGN_ERROR')


@router.get('/api/campaigns/:campaign_id')
def get_campaign(request: Request, campaign_id: str):
    """Get campaign details"""
    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        campaign = manager.get(campaign_id)

        if not campaign:
            return error_response('Campaign not found', 404)

        return success_response(campaign.to_dict())

    except Exception:
        logger.exception("Campaign lookup failed")
        return error_response('Campaign unavailable', 500, 'CAMPAIGN_ERROR')


@router.post('/api/campaigns/:campaign_id/start')
def start_campaign(request: Request, campaign_id: str):
    """Start campaign"""
    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        campaign = manager.start(campaign_id)

        if not campaign:
            return error_response('Campaign not found', 404)

        return success_response(campaign.to_dict(), 'Campaign started')

    except (TypeError, ValueError):
        return error_response('Campaign cannot be started in its current state', 400, 'INVALID_CAMPAIGN_STATE')
    except Exception:
        logger.exception("Campaign start failed")
        return error_response('Campaign could not be started', 500, 'CAMPAIGN_ERROR')


@router.post('/api/campaigns/:campaign_id/pause')
def pause_campaign(request: Request, campaign_id: str):
    """Pause a campaign and cancel only its queued jobs."""
    try:
        from .campaigns import get_campaign_manager
        campaign = get_campaign_manager().pause(campaign_id)
        if not campaign:
            return error_response('Campaign not found', 404, 'NOT_FOUND')
        return success_response(campaign.to_dict(), 'Campaign paused')
    except (TypeError, ValueError):
        return error_response('Campaign cannot be paused in its current state', 400, 'INVALID_CAMPAIGN_STATE')
    except Exception:
        logger.exception("Campaign pause failed")
        return error_response('Campaign could not be paused', 500, 'CAMPAIGN_ERROR')


@router.post('/api/campaigns/:campaign_id/resume')
def resume_campaign(request: Request, campaign_id: str):
    """Resume a paused campaign and enqueue remaining recipients."""
    try:
        from .campaigns import get_campaign_manager
        campaign = get_campaign_manager().resume(campaign_id)
        if not campaign:
            return error_response('Campaign not found', 404, 'NOT_FOUND')
        return success_response(campaign.to_dict(), 'Campaign resumed')
    except (TypeError, ValueError):
        return error_response('Campaign cannot be resumed in its current state', 400, 'INVALID_CAMPAIGN_STATE')
    except Exception:
        logger.exception("Campaign resume failed")
        return error_response('Campaign could not be resumed', 500, 'CAMPAIGN_ERROR')


@router.delete('/api/campaigns/:campaign_id')
def delete_campaign(request: Request, campaign_id: str):
    """Delete a campaign that is not running."""
    try:
        from .campaigns import get_campaign_manager
        if get_campaign_manager().delete(campaign_id):
            return success_response(message='Campaign deleted')
        return error_response('Campaign not found', 404, 'NOT_FOUND')
    except (TypeError, ValueError):
        return error_response('Campaign cannot be deleted in its current state', 400, 'INVALID_CAMPAIGN_STATE')
    except Exception:
        logger.exception("Campaign deletion failed")
        return error_response('Campaign could not be deleted', 500, 'CAMPAIGN_ERROR')


# Webhooks
@router.post('/api/webhooks/zeptomail')
def handle_webhook(request: Request):
    """Handle ZeptoMail webhook"""
    try:
        from .webhooks import get_webhook_handler

        handler = get_webhook_handler()
        signature = request.get_header('producer-signature') or request.get_header(
            'X-Webhook-Signature', ''
        )
        payload = request.json
        if payload is None and request.raw_body:
            decoded = request.raw_body.decode('utf-8')
            if decoded.startswith('data='):
                decoded = unquote_plus(decoded.split('=', 1)[1])
            payload = json.loads(decoded)

        result = handler.handle(payload or {}, signature, raw_body=request.raw_body)

        return json_response(result, 200 if result['success'] else 400)

    except Exception:
        logger.exception("Webhook route failed")
        return error_response('Webhook could not be processed', 400, 'WEBHOOK_ERROR')


@router.get('/api/webhooks/outbox')
def webhook_outbox_stats(request: Request):
    """Get durable webhook callback outbox statistics."""
    try:
        from .webhooks import get_webhook_handler
        return success_response(get_webhook_handler().get_outbox_stats())
    except Exception:
        logger.exception("Webhook outbox stats failed")
        return error_response('Webhook outbox stats unavailable', 500, 'WEBHOOK_ERROR')


# Immutable Template Artifact v1 Registry
@router.get('/api/artifacts')
def list_artifacts(request: Request):
    """List published immutable Template Artifact v1 revisions."""
    try:
        from .database import get_artifact_repository

        limit = max(1, min(500, int(request.get_param('limit', 50))))
        items = get_artifact_repository().list_artifacts(limit=limit)
        return success_response({'artifacts': items, 'total': len(items)})
    except (TypeError, ValueError):
        return error_response('Invalid artifact list parameters', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("Artifact listing failed")
        return error_response('Artifacts unavailable', 500, 'ARTIFACT_ERROR')


@router.post('/api/artifacts')
def publish_artifact(request: Request):
    """Build or validate and publish an immutable Template Artifact v1 revision."""
    data = request.json
    if not data or not isinstance(data, dict):
        return error_response('Request body required', 400, 'INVALID_ARTIFACT')
    try:
        from .database import get_artifact_repository

        if data.get('content_sha256'):
            artifact = TemplateArtifact.model_validate(data)
        else:
            artifact = TemplateArtifact.build(
                artifact_id=data['artifact_id'],
                revision=int(data['revision']),
                source_format=data['source_format'],
                renderer=data['renderer'],
                subject_template=data['subject_template'],
                html=data['html'],
                text=data['text'],
                preview_text_template=data.get('preview_text_template', ''),
                variables=data.get('variables', ()),
                legal_footer_required=bool(data.get('legal_footer_required', False)),
                unsubscribe_required=bool(data.get('unsubscribe_required', False)),
                metadata=data.get('metadata'),
                source_revision=data.get('source_revision'),
            )
        published = get_artifact_repository().publish(artifact)
        return success_response(published.to_dict(), 'Template artifact published')
    except TemplateArtifactError as exc:
        return error_response(str(exc), 409, 'ARTIFACT_CONFLICT')
    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc), 400, 'INVALID_ARTIFACT')
    except Exception:
        logger.exception("Artifact publish failed")
        return error_response('Artifact could not be published', 500, 'ARTIFACT_ERROR')


@router.get('/api/artifacts/:artifact_id')
def get_artifact(request: Request, artifact_id: str):
    """Retrieve the latest or a specific immutable Template Artifact v1 revision."""
    try:
        from .database import get_artifact_repository

        rev_param = request.get_param('revision')
        revision = int(rev_param) if rev_param is not None else None
        artifact = get_artifact_repository().get(artifact_id, revision=revision)
        if not artifact:
            return error_response('Artifact not found', 404, 'NOT_FOUND')
        return success_response(artifact.to_dict())
    except (TypeError, ValueError):
        return error_response('Invalid revision parameter', 400, 'INVALID_PARAMETERS')
    except Exception:
        logger.exception("Artifact lookup failed")
        return error_response('Artifact unavailable', 500, 'ARTIFACT_ERROR')


# RFC 8058 One-Click Unsubscribe (Public, HMAC-signed token)
@router.post('/api/unsubscribe/:token')
def handle_rfc8058_unsubscribe(request: Request, token: str):
    """Process an RFC 8058 one-click unsubscribe POST request."""
    try:
        from .unsubscribe import verify_unsubscribe_token
        from .database import get_database

        raw_text = request.raw_body.decode('utf-8', errors='replace') if request.raw_body else ''
        parsed_form = parse_qs(raw_text)
        one_click_values = parsed_form.get('List-Unsubscribe', [])
        if 'One-Click' not in one_click_values:
            return error_response(
                'RFC 8058 requires form body List-Unsubscribe=One-Click',
                400,
                'INVALID_UNSUBSCRIBE_REQUEST',
            )

        claims = verify_unsubscribe_token(unquote(token))
        if not claims:
            return error_response('Invalid or expired unsubscribe token', 400, 'INVALID_UNSUBSCRIBE_TOKEN')

        email = claims['email']
        campaign_id = claims.get('campaign_id')
        db = get_database()
        with db.connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO email_suppressions (email, reason, source, created_at)
                VALUES (?, 'unsubscribed', 'rfc8058', ?)
                """,
                (email, utc_iso()),
            )
            conn.commit()

        try:
            from .analytics import get_analytics
            get_analytics().track_unsubscribed(None, email, campaign_id)
        except Exception:
            pass

        if campaign_id:
            try:
                from .campaigns import get_campaign_manager
                get_campaign_manager().update_recipient_status(campaign_id, email, 'unsubscribed')
            except Exception:
                pass

        try:
            from .audit import AuditAction, get_audit_logger_for_db
            get_audit_logger_for_db(db.db_path).log(
                AuditAction.API_REQUEST,
                'unsubscribe',
                f"RFC 8058 one-click unsubscribe processed for {email}",
                {'email': email, 'campaign_id': campaign_id},
                request_id=request.request_id,
            )
        except Exception:
            pass

        return success_response({'email': email, 'unsubscribed': True}, 'Unsubscribed successfully')
    except Exception:
        logger.exception("Unsubscribe handling failed")
        return error_response('Unsubscribe could not be processed', 500, 'UNSUBSCRIBE_ERROR')


# Metrics (Prometheus format)
@router.get('/api/metrics')
def prometheus_metrics(request: Request):
    """Prometheus metrics endpoint"""
    try:
        from .health import get_metrics

        metrics = get_metrics()
        body = metrics.export_prometheus().encode('utf-8')

        return body, 200, {
            'Content-Type': 'text/plain; charset=utf-8',
            'Content-Length': str(len(body))
        }

    except Exception:
        logger.exception("Metrics export failed")
        return error_response('Metrics unavailable', 500, 'METRICS_ERROR')


# =============================================================================
# API Server
# =============================================================================

class BOBAPIServer:
    """
    BOB Mailer API Server
    Break Ordinary Boundaries

    Lightweight REST API server for BOB Mailer
    """

    def __init__(self, host: str = None, port: int = None):
        self.host = settings.api_host if host is None else host
        self.port = settings.api_port if port is None else port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self, blocking: bool = True):
        """
        Start the API server

        Args:
            blocking: If True, block until server stops
        """
        self._server = ThreadingHTTPServer((self.host, self.port), BOBAPIHandler)
        # Port 0 is useful for tests and supervised ephemeral instances; make
        # the bound port part of the server's truthful runtime state.
        self.port = self._server.server_address[1]

        logger.info(f"BOB Mailer API Server starting on http://{self.host}:{self.port}")
        print(f"""
╔══════════════════════════════════════════════════════════════════╗
║                BOB Mailer API Server v3.0                        ║
║                Break Ordinary Boundaries                         ║
╠══════════════════════════════════════════════════════════════════╣
║  Server running on: http://{self.host}:{self.port:<24}          ║
║                                                                  ║
║  Endpoints:                                                      ║
║    GET  /api/health          - Health check                      ║
║    GET  /api/version         - Version info                      ║
║    POST /api/send            - Send email                        ║
║    POST /api/queue/enqueue   - Queue email                       ║
║    GET  /api/queue/stats     - Queue statistics                  ║
║    GET  /api/analytics       - Analytics                         ║
║    GET  /api/campaigns       - List campaigns                    ║
║    GET  /api/metrics         - Prometheus metrics                ║
║                                                                  ║
║  Press Ctrl+C to stop                                            ║
╚══════════════════════════════════════════════════════════════════╝
""")

        if blocking:
            previous_sigterm = None
            if threading.current_thread() is threading.main_thread():
                def _handle_sigterm(signum, frame):
                    logger.info("Signal %s received, shutting down API server...", signum)
                    threading.Thread(target=self.stop, daemon=True).start()

                previous_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)
            try:
                self._server.serve_forever()
            except KeyboardInterrupt:
                logger.info("Shutting down API server...")
                self._server.shutdown()
            finally:
                if previous_sigterm is not None:
                    signal.signal(signal.SIGTERM, previous_sigterm)
        else:
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()

    def stop(self):
        """Stop the API server"""
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            logger.info("API server stopped")


def run_server(host: str = None, port: int = None):
    """Run the API server"""
    server = BOBAPIServer(host=host, port=port)
    server.start(blocking=True)


# =============================================================================
# CLI Integration
# =============================================================================

def add_api_commands(subparsers):
    """Add API commands to CLI parser"""
    p = subparsers.add_parser('api', help='Start REST API server')
    p.add_argument('--host', '-H', default=settings.api_host, help='Host to bind to')
    p.add_argument('--port', '-p', type=int, default=settings.api_port, help='Port to listen on')
