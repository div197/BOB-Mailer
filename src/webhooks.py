"""
BOB Mailer - Webhook Handler
Break Ordinary Boundaries

Handles delivery event webhooks from ZeptoMail
"""

import json
import hmac
import hashlib
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, asdict
from enum import Enum
import threading
import queue

from .config import settings

logger = logging.getLogger(__name__)


class WebhookEventType(Enum):
    """ZeptoMail webhook event types"""
    SENT = "sent"
    DELIVERED = "delivered"
    OPENED = "opened"
    CLICKED = "clicked"
    BOUNCED = "bounced"
    SOFT_BOUNCED = "soft_bounced"
    COMPLAINED = "complained"
    UNSUBSCRIBED = "unsubscribed"
    DROPPED = "dropped"
    DEFERRED = "deferred"


@dataclass
class WebhookEvent:
    """Parsed webhook event"""
    id: str
    type: WebhookEventType
    timestamp: str
    recipient: str
    message_id: Optional[str] = None
    request_id: Optional[str] = None
    subject: Optional[str] = None
    campaign_id: Optional[str] = None
    job_id: Optional[str] = None

    # Event-specific data
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    geo_location: Optional[Dict[str, Any]] = None

    # Click data
    url: Optional[str] = None

    # Bounce data
    bounce_type: Optional[str] = None
    bounce_code: Optional[str] = None
    bounce_description: Optional[str] = None

    # Complaint data
    complaint_type: Optional[str] = None

    # Raw data
    raw_payload: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "timestamp": self.timestamp,
            "recipient": self.recipient,
            "message_id": self.message_id,
            "request_id": self.request_id,
            "campaign_id": self.campaign_id,
            "job_id": self.job_id,
            "url": self.url,
            "bounce_type": self.bounce_type,
            "user_agent": self.user_agent,
            "ip_address": self.ip_address,
            "geo_location": self.geo_location
        }


class WebhookHandler:
    """
    BOB Mailer Webhook Handler
    Break Ordinary Boundaries

    Processes delivery webhooks from ZeptoMail:
    - Event parsing and validation
    - Signature verification
    - Async event processing
    - Callback registration
    - Analytics integration
    """

    # ZeptoMail event type mapping
    EVENT_TYPE_MAP = {
        "sent": WebhookEventType.SENT,
        "delivered": WebhookEventType.DELIVERED,
        "opened": WebhookEventType.OPENED,
        "open": WebhookEventType.OPENED,
        "clicked": WebhookEventType.CLICKED,
        "click": WebhookEventType.CLICKED,
        "bounced": WebhookEventType.BOUNCED,
        "bounce": WebhookEventType.BOUNCED,
        "hard_bounce": WebhookEventType.BOUNCED,
        "soft_bounce": WebhookEventType.SOFT_BOUNCED,
        "soft_bounced": WebhookEventType.SOFT_BOUNCED,
        "complaint": WebhookEventType.COMPLAINED,
        "complained": WebhookEventType.COMPLAINED,
        "spam_complaint": WebhookEventType.COMPLAINED,
        "unsubscribed": WebhookEventType.UNSUBSCRIBED,
        "unsubscribe": WebhookEventType.UNSUBSCRIBED,
        "dropped": WebhookEventType.DROPPED,
        "drop": WebhookEventType.DROPPED,
        "deferred": WebhookEventType.DEFERRED,
        "defer": WebhookEventType.DEFERRED
    }

    def __init__(self, secret_key: str = None):
        """
        Initialize webhook handler

        Args:
            secret_key: Webhook signature secret (for verification)
        """
        self.secret_key = secret_key or settings.webhook_secret
        self._callbacks: Dict[WebhookEventType, List[Callable]] = {}
        self._event_queue: queue.Queue = queue.Queue(maxsize=10000)
        self._processing_thread: Optional[threading.Thread] = None
        self._running = False
        self._processed_count = 0
        self._error_count = 0

        # Register default callbacks
        self._register_default_callbacks()

        logger.info("BOB Webhook Handler initialized")

    def _register_default_callbacks(self):
        """Register default event callbacks"""
        # Analytics integration
        def update_analytics(event: WebhookEvent):
            try:
                from .analytics import get_analytics
                analytics = get_analytics()

                if event.type == WebhookEventType.SENT:
                    analytics.track_sent(event.job_id, event.recipient, event.campaign_id)
                elif event.type == WebhookEventType.DELIVERED:
                    analytics.track_delivered(event.job_id, event.recipient, event.campaign_id)
                elif event.type == WebhookEventType.OPENED:
                    analytics.track_opened(event.job_id, event.recipient, event.campaign_id, {
                        "user_agent": event.user_agent,
                        "ip": event.ip_address
                    })
                elif event.type == WebhookEventType.CLICKED:
                    analytics.track_clicked(event.job_id, event.recipient, event.campaign_id, event.url)
                elif event.type in [WebhookEventType.BOUNCED, WebhookEventType.SOFT_BOUNCED]:
                    analytics.track_bounced(event.job_id, event.recipient, event.campaign_id, event.bounce_type)
                elif event.type == WebhookEventType.DROPPED:
                    analytics.track_failed(event.job_id, event.recipient, event.campaign_id, "dropped")

            except Exception as e:
                logger.error(f"Analytics callback error: {e}")

        # Register for all event types
        for event_type in WebhookEventType:
            self.register_callback(event_type, update_analytics)

        # Campaign integration
        def update_campaign(event: WebhookEvent):
            if not event.campaign_id:
                return

            try:
                from .campaigns import get_campaign_manager
                manager = get_campaign_manager()

                status_map = {
                    WebhookEventType.SENT: "sent",
                    WebhookEventType.DELIVERED: "delivered",
                    WebhookEventType.OPENED: "opened",
                    WebhookEventType.CLICKED: "clicked",
                    WebhookEventType.BOUNCED: "bounced",
                    WebhookEventType.SOFT_BOUNCED: "bounced",
                    WebhookEventType.COMPLAINED: "complained",
                    WebhookEventType.UNSUBSCRIBED: "unsubscribed"
                }

                status = status_map.get(event.type)
                if status:
                    manager.update_recipient_status(event.campaign_id, event.recipient, status)

            except Exception as e:
                logger.error(f"Campaign callback error: {e}")

        for event_type in WebhookEventType:
            self.register_callback(event_type, update_campaign)

    # =========================================================================
    # Signature Verification
    # =========================================================================

    def verify_signature(self, payload: bytes, signature: str) -> bool:
        """
        Verify webhook signature

        Args:
            payload: Raw request body
            signature: Signature from header

        Returns:
            True if signature is valid
        """
        if not self.secret_key:
            logger.warning("No webhook secret configured, skipping verification")
            return True

        try:
            expected = hmac.new(
                self.secret_key.encode(),
                payload,
                hashlib.sha256
            ).hexdigest()

            return hmac.compare_digest(expected, signature)
        except Exception as e:
            logger.error(f"Signature verification error: {e}")
            return False

    # =========================================================================
    # Event Parsing
    # =========================================================================

    def parse_event(self, payload: Dict[str, Any]) -> Optional[WebhookEvent]:
        """
        Parse webhook payload into event object

        Args:
            payload: Webhook JSON payload

        Returns:
            WebhookEvent or None if parsing fails
        """
        try:
            # ZeptoMail webhook format varies, handle different structures
            event_data = payload.get('data', payload)

            # Get event type
            event_type_str = (
                event_data.get('event') or
                event_data.get('type') or
                event_data.get('event_type') or
                payload.get('event') or
                'unknown'
            ).lower()

            event_type = self.EVENT_TYPE_MAP.get(event_type_str)
            if not event_type:
                logger.warning(f"Unknown webhook event type: {event_type_str}")
                return None

            # Extract common fields
            recipient = (
                event_data.get('recipient') or
                event_data.get('email') or
                event_data.get('to_email') or
                event_data.get('address') or
                ''
            )

            # Generate event ID
            import uuid
            event_id = (
                event_data.get('event_id') or
                event_data.get('id') or
                str(uuid.uuid4())
            )

            # Extract references
            message_id = (
                event_data.get('message_id') or
                event_data.get('msg_id') or
                event_data.get('mail_id')
            )

            request_id = event_data.get('request_id')

            # Try to extract job_id and campaign_id from client_reference or metadata
            client_ref = event_data.get('client_reference', '')
            job_id = event_data.get('job_id')
            campaign_id = event_data.get('campaign_id')

            # Parse client_reference if structured
            # Formats supported:
            #   - "campaign:{campaign_id}:{email}" - from campaign sends
            #   - "{job_id}" - simple job reference
            #   - "{job_id}:{campaign_id}" - job with campaign
            if client_ref and ':' in client_ref:
                parts = client_ref.split(':')
                if parts[0] == 'campaign' and len(parts) >= 2:
                    # Campaign format: campaign:{campaign_id}:{email}
                    campaign_id = campaign_id or parts[1]
                elif len(parts) >= 2:
                    # Legacy format: {job_id}:{campaign_id}
                    job_id = job_id or parts[0]
                    campaign_id = campaign_id or parts[1]
            elif client_ref:
                # Simple job_id reference
                job_id = job_id or client_ref

            event = WebhookEvent(
                id=event_id,
                type=event_type,
                timestamp=event_data.get('timestamp') or datetime.utcnow().isoformat(),
                recipient=recipient,
                message_id=message_id,
                request_id=request_id,
                subject=event_data.get('subject'),
                job_id=job_id,
                campaign_id=campaign_id,
                raw_payload=payload
            )

            # Event-specific parsing
            if event_type in [WebhookEventType.OPENED, WebhookEventType.CLICKED]:
                event.user_agent = event_data.get('user_agent') or event_data.get('ua')
                event.ip_address = event_data.get('ip') or event_data.get('ip_address')

                geo = event_data.get('geo') or event_data.get('location')
                if geo:
                    event.geo_location = geo

            if event_type == WebhookEventType.CLICKED:
                event.url = event_data.get('url') or event_data.get('link')

            if event_type in [WebhookEventType.BOUNCED, WebhookEventType.SOFT_BOUNCED]:
                bounce_data = event_data.get('bounce', {})
                event.bounce_type = bounce_data.get('type') or event_data.get('bounce_type')
                event.bounce_code = bounce_data.get('code') or event_data.get('bounce_code')
                event.bounce_description = bounce_data.get('description') or event_data.get('bounce_description')

            if event_type == WebhookEventType.COMPLAINED:
                event.complaint_type = event_data.get('complaint_type') or event_data.get('feedback_type')

            return event

        except Exception as e:
            logger.error(f"Error parsing webhook event: {e}")
            return None

    # =========================================================================
    # Callback Registration
    # =========================================================================

    def register_callback(
        self,
        event_type: WebhookEventType,
        callback: Callable[[WebhookEvent], None]
    ):
        """
        Register callback for event type

        Args:
            event_type: Event type to listen for
            callback: Callback function
        """
        if event_type not in self._callbacks:
            self._callbacks[event_type] = []
        self._callbacks[event_type].append(callback)

    def on_sent(self, callback: Callable):
        """Register sent event callback"""
        self.register_callback(WebhookEventType.SENT, callback)
        return callback

    def on_delivered(self, callback: Callable):
        """Register delivered event callback"""
        self.register_callback(WebhookEventType.DELIVERED, callback)
        return callback

    def on_opened(self, callback: Callable):
        """Register opened event callback"""
        self.register_callback(WebhookEventType.OPENED, callback)
        return callback

    def on_clicked(self, callback: Callable):
        """Register clicked event callback"""
        self.register_callback(WebhookEventType.CLICKED, callback)
        return callback

    def on_bounced(self, callback: Callable):
        """Register bounced event callback"""
        self.register_callback(WebhookEventType.BOUNCED, callback)
        self.register_callback(WebhookEventType.SOFT_BOUNCED, callback)
        return callback

    def on_complained(self, callback: Callable):
        """Register complained event callback"""
        self.register_callback(WebhookEventType.COMPLAINED, callback)
        return callback

    def on_unsubscribed(self, callback: Callable):
        """Register unsubscribed event callback"""
        self.register_callback(WebhookEventType.UNSUBSCRIBED, callback)
        return callback

    # =========================================================================
    # Event Processing
    # =========================================================================

    def handle(self, payload: Dict[str, Any], signature: str = None) -> Dict[str, Any]:
        """
        Handle incoming webhook

        Args:
            payload: Webhook JSON payload
            signature: Request signature (optional)

        Returns:
            Response dict
        """
        # Verify signature if provided
        if signature and not self.verify_signature(json.dumps(payload).encode(), signature):
            logger.warning("Invalid webhook signature")
            return {"success": False, "error": "Invalid signature"}

        # Parse event
        event = self.parse_event(payload)
        if not event:
            return {"success": False, "error": "Failed to parse event"}

        # Process event
        self._process_event(event)

        return {
            "success": True,
            "event_id": event.id,
            "event_type": event.type.value
        }

    def _process_event(self, event: WebhookEvent):
        """Process a single event"""
        try:
            callbacks = self._callbacks.get(event.type, [])

            for callback in callbacks:
                try:
                    callback(event)
                except Exception as e:
                    logger.error(f"Callback error for {event.type.value}: {e}")

            self._processed_count += 1
            logger.debug(f"Processed webhook event: {event.type.value} for {event.recipient}")

        except Exception as e:
            self._error_count += 1
            logger.error(f"Error processing event: {e}")

    def handle_async(self, payload: Dict[str, Any], signature: str = None):
        """
        Queue event for async processing

        Args:
            payload: Webhook JSON payload
            signature: Request signature
        """
        if signature and not self.verify_signature(json.dumps(payload).encode(), signature):
            logger.warning("Invalid webhook signature")
            return

        event = self.parse_event(payload)
        if event:
            try:
                self._event_queue.put_nowait(event)
            except queue.Full:
                logger.warning("Event queue full, dropping event")

    def start_async_processing(self):
        """Start async event processing thread"""
        if self._processing_thread and self._processing_thread.is_alive():
            return

        self._running = True
        self._processing_thread = threading.Thread(
            target=self._process_queue,
            daemon=True
        )
        self._processing_thread.start()
        logger.info("Started async webhook processing")

    def stop_async_processing(self):
        """Stop async event processing"""
        self._running = False
        if self._processing_thread:
            self._processing_thread.join(timeout=5.0)
        logger.info("Stopped async webhook processing")

    def _process_queue(self):
        """Process events from queue"""
        while self._running:
            try:
                event = self._event_queue.get(timeout=1.0)
                self._process_event(event)
                self._event_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Queue processing error: {e}")

    # =========================================================================
    # Stats
    # =========================================================================

    def get_stats(self) -> Dict[str, Any]:
        """Get handler statistics"""
        return {
            "processed_count": self._processed_count,
            "error_count": self._error_count,
            "queue_size": self._event_queue.qsize(),
            "is_running": self._running,
            "registered_callbacks": {
                event_type.value: len(callbacks)
                for event_type, callbacks in self._callbacks.items()
            }
        }


# =============================================================================
# Webhook Server (Simple HTTP)
# =============================================================================

class WebhookServer:
    """
    Simple webhook server for development/testing

    For production, use your web framework's routing
    """

    def __init__(self, handler: WebhookHandler, port: int = 8080):
        self.handler = handler
        self.port = port
        self._server = None

    def start(self):
        """Start webhook server"""
        from http.server import HTTPServer, BaseHTTPRequestHandler
        import json

        handler = self.handler

        class WebhookHTTPHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path == '/webhook':
                    content_length = int(self.headers.get('Content-Length', 0))
                    body = self.rfile.read(content_length)

                    try:
                        payload = json.loads(body.decode('utf-8'))
                        signature = self.headers.get('X-Webhook-Signature', '')

                        result = handler.handle(payload, signature)

                        self.send_response(200 if result['success'] else 400)
                        self.send_header('Content-Type', 'application/json')
                        self.end_headers()
                        self.wfile.write(json.dumps(result).encode())
                    except Exception as e:
                        self.send_response(500)
                        self.end_headers()
                        self.wfile.write(f"Error: {e}".encode())
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format, *args):
                logger.debug(f"Webhook request: {args}")

        self._server = HTTPServer(('0.0.0.0', self.port), WebhookHTTPHandler)
        logger.info(f"Webhook server started on port {self.port}")
        self._server.serve_forever()

    def stop(self):
        """Stop webhook server"""
        if self._server:
            self._server.shutdown()


# =============================================================================
# Global Instance
# =============================================================================

_webhook_handler: Optional[WebhookHandler] = None


def get_webhook_handler() -> WebhookHandler:
    """Get global webhook handler instance"""
    global _webhook_handler
    if _webhook_handler is None:
        _webhook_handler = WebhookHandler()
    return _webhook_handler
