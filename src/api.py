"""
BOB Mailer - REST API Server
Break Ordinary Boundaries

Lightweight REST API for BOB Mailer
Uses Python's built-in http.server (no Flask/FastAPI dependency)
"""

import json
import logging
import re
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Dict, Any, Optional, Callable, Tuple
from datetime import datetime
from functools import wraps

from .config import settings

logger = logging.getLogger(__name__)


# =============================================================================
# Response Helpers
# =============================================================================

def json_response(data: Any, status: int = 200) -> Tuple[bytes, int, Dict[str, str]]:
    """Create JSON response"""
    body = json.dumps(data, default=str).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Content-Length': str(len(body)),
        'X-Powered-By': 'BOB-Mailer/2.0'
    }
    return body, status, headers


def error_response(message: str, status: int = 400, code: str = None) -> Tuple[bytes, int, Dict[str, str]]:
    """Create error response"""
    data = {
        'success': False,
        'error': {
            'message': message,
            'code': code or f'ERR_{status}'
        }
    }
    return json_response(data, status)


def success_response(data: Any = None, message: str = "Success") -> Tuple[bytes, int, Dict[str, str]]:
    """Create success response"""
    response = {
        'success': True,
        'message': message
    }
    if data is not None:
        response['data'] = data
    return json_response(response, 200)


# =============================================================================
# Router
# =============================================================================

class Router:
    """Simple URL router"""

    def __init__(self):
        self.routes: Dict[str, Dict[str, Callable]] = {}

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

    def match(self, method: str, path: str) -> Tuple[Optional[Callable], Dict[str, str]]:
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

        # Read body
        content_length = int(handler.headers.get('Content-Length', 0))
        self.raw_body = handler.rfile.read(content_length) if content_length > 0 else b''

        # Parse JSON body
        self._json = None
        if self.raw_body and 'application/json' in self.headers.get('Content-Type', ''):
            try:
                self._json = json.loads(self.raw_body.decode('utf-8'))
            except json.JSONDecodeError:
                pass

    @property
    def json(self) -> Optional[Dict]:
        """Get JSON body"""
        return self._json

    def get_param(self, name: str, default: Any = None) -> Any:
        """Get query parameter"""
        values = self.query.get(name, [])
        return values[0] if values else default


# =============================================================================
# API Handler
# =============================================================================

# Global router
router = Router()


class BOBAPIHandler(BaseHTTPRequestHandler):
    """BOB Mailer API request handler"""

    server_version = 'BOB-Mailer/2.0'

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
        try:
            request = Request(self)

            # Match route
            handler, params = router.match(request.method, request.path)

            if handler:
                # Call handler
                result = handler(request, **params)

                if isinstance(result, tuple):
                    body, status, headers = result
                else:
                    body, status, headers = json_response(result)

                self.send_response(status)
                self._send_cors_headers()
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)
            else:
                # Not found
                body, status, headers = error_response('Not found', 404, 'NOT_FOUND')
                self.send_response(status)
                self._send_cors_headers()
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

        except Exception as e:
            logger.exception(f"API error: {e}")
            body, status, headers = error_response(str(e), 500, 'INTERNAL_ERROR')
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

    def _send_cors_headers(self):
        """Send CORS headers"""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key')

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
        return json_response(health.to_dict())
    except Exception as e:
        return json_response({'status': 'ok', 'timestamp': datetime.utcnow().isoformat()})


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
        return json_response({'ready': True, 'status': 'ok'})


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
        from .sender import ZeptoMailer
        from .validators import validate_email

        # Validate email
        validation = validate_email(data['to'])
        if not validation.valid:
            return error_response(f'Invalid email: {validation.errors[0]}', 400, 'INVALID_EMAIL')

        mailer = ZeptoMailer()
        result = mailer.send(
            to=data['to'],
            subject=data['subject'],
            html=data.get('html', f"<p>{data.get('text', '')}</p>"),
            text=data.get('text'),
            from_email=data.get('from_email'),
            from_name=data.get('from_name'),
            reply_to=data.get('reply_to'),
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

    except Exception as e:
        return error_response(str(e), 500)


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
        from .sender import ZeptoMailer

        mailer = ZeptoMailer()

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

    except Exception as e:
        return error_response(str(e), 500)


# Queue Operations
@router.post('/api/queue/enqueue')
def enqueue_email(request: Request):
    """Add email to queue"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)

    try:
        from .queue import get_queue

        queue = get_queue()
        job = queue.enqueue(
            to=data['to'],
            subject=data['subject'],
            html=data.get('html', f"<p>{data.get('text', '')}</p>"),
            text=data.get('text'),
            priority=data.get('priority', 5)
        )

        return success_response({
            'job_id': job.id,
            'status': job.status
        }, 'Email queued successfully')

    except Exception as e:
        return error_response(str(e), 500)


@router.get('/api/queue/stats')
def queue_stats(request: Request):
    """Get queue statistics"""
    try:
        from .queue import get_queue

        queue = get_queue()
        stats = queue.stats()

        return success_response(stats)

    except Exception as e:
        return error_response(str(e), 500)


@router.get('/api/queue/jobs')
def list_jobs(request: Request):
    """List queue jobs"""
    try:
        from .queue import get_queue

        queue = get_queue()
        status = request.get_param('status')
        limit = int(request.get_param('limit', 50))

        jobs = queue.get_jobs(status=status, limit=limit)

        return success_response({
            'jobs': [
                {
                    'id': j.id,
                    'to': j.to,
                    'subject': j.subject,
                    'status': j.status,
                    'priority': j.priority,
                    'created_at': j.created_at
                }
                for j in jobs
            ],
            'total': len(jobs)
        })

    except Exception as e:
        return error_response(str(e), 500)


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
            'completed_at': job.completed_at,
            'error': job.error,
            'request_id': job.request_id
        })

    except Exception as e:
        return error_response(str(e), 500)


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

    except Exception as e:
        return error_response(str(e), 500)


# Analytics
@router.get('/api/analytics')
def get_analytics(request: Request):
    """Get analytics summary"""
    try:
        from .analytics import get_analytics

        analytics = get_analytics()
        days = int(request.get_param('days', 7))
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

    except Exception as e:
        return error_response(str(e), 500)


# Campaigns
@router.get('/api/campaigns')
def list_campaigns(request: Request):
    """List campaigns"""
    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        limit = int(request.get_param('limit', 50))
        campaigns = manager.list(limit=limit)

        return success_response({
            'campaigns': [c.to_dict() for c in campaigns],
            'total': len(campaigns)
        })

    except Exception as e:
        return error_response(str(e), 500)


@router.post('/api/campaigns')
def create_campaign(request: Request):
    """Create new campaign"""
    data = request.json
    if not data:
        return error_response('Request body required', 400)

    try:
        from .campaigns import get_campaign_manager

        manager = get_campaign_manager()
        campaign = manager.create(
            name=data['name'],
            subject=data['subject'],
            html_content=data['html_content'],
            text_content=data.get('text_content'),
            recipients=data.get('recipients', []),
            tags=data.get('tags', [])
        )

        return success_response(campaign.to_dict(), 'Campaign created')

    except Exception as e:
        return error_response(str(e), 500)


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

    except Exception as e:
        return error_response(str(e), 500)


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

    except Exception as e:
        return error_response(str(e), 400)


# Webhooks
@router.post('/api/webhooks/zeptomail')
def handle_webhook(request: Request):
    """Handle ZeptoMail webhook"""
    try:
        from .webhooks import get_webhook_handler

        handler = get_webhook_handler()
        signature = request.headers.get('X-Webhook-Signature', '')

        result = handler.handle(request.json or {}, signature)

        return json_response(result, 200 if result['success'] else 400)

    except Exception as e:
        return error_response(str(e), 500)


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

    except Exception as e:
        return error_response(str(e), 500)


# =============================================================================
# API Server
# =============================================================================

class BOBAPIServer:
    """
    BOB Mailer API Server
    Break Ordinary Boundaries

    Lightweight REST API server for BOB Mailer
    """

    def __init__(self, host: str = '0.0.0.0', port: int = 8080):
        self.host = host
        self.port = port
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self, blocking: bool = True):
        """
        Start the API server

        Args:
            blocking: If True, block until server stops
        """
        self._server = HTTPServer((self.host, self.port), BOBAPIHandler)

        logger.info(f"BOB Mailer API Server starting on http://{self.host}:{self.port}")
        print(f"""
╔══════════════════════════════════════════════════════════════════╗
║                BOB Mailer API Server v2.0                        ║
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
            try:
                self._server.serve_forever()
            except KeyboardInterrupt:
                logger.info("Shutting down API server...")
                self._server.shutdown()
        else:
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()

    def stop(self):
        """Stop the API server"""
        if self._server:
            self._server.shutdown()
            logger.info("API server stopped")


def run_server(host: str = '0.0.0.0', port: int = 8080):
    """Run the API server"""
    server = BOBAPIServer(host=host, port=port)
    server.start(blocking=True)


# =============================================================================
# CLI Integration
# =============================================================================

def add_api_commands(subparsers):
    """Add API commands to CLI parser"""
    p = subparsers.add_parser('api', help='Start REST API server')
    p.add_argument('--host', '-H', default='0.0.0.0', help='Host to bind to')
    p.add_argument('--port', '-p', type=int, default=8080, help='Port to listen on')
