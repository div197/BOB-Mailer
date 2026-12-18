"""
BOB Mailer - Webhook Handler
Break Ordinary Boundaries

Handles delivery event webhooks from ZeptoMail
"""

from datetime import timedelta
import json
import hmac
import hashlib
import base64
import logging
import time
from typing import Any
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
import threading
import queue
from urllib.parse import unquote, unquote_plus

from .config import settings
from .database import Database, EmailEvent, EventRepository, get_database
from .time_utils import utc_iso, utc_now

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
    message_id: str | None = None
    request_id: str | None = None
    subject: str | None = None
    campaign_id: str | None = None
    job_id: str | None = None

    # Event-specific data
    user_agent: str | None = None
    ip_address: str | None = None
    geo_location: dict[str, Any] | None = None

    # Click data
    url: str | None = None

    # Bounce data
    bounce_type: str | None = None
    bounce_code: str | None = None
    bounce_description: str | None = None

    # Complaint data
    complaint_type: str | None = None

    # Raw data
    raw_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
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
        "email_open": WebhookEventType.OPENED,
        "email_opened": WebhookEventType.OPENED,
        "email_opens": WebhookEventType.OPENED,
        "clicked": WebhookEventType.CLICKED,
        "click": WebhookEventType.CLICKED,
        "email_click": WebhookEventType.CLICKED,
        "email_clicked": WebhookEventType.CLICKED,
        "email_clicks": WebhookEventType.CLICKED,
        "bounced": WebhookEventType.BOUNCED,
        "bounce": WebhookEventType.BOUNCED,
        "hard_bounce": WebhookEventType.BOUNCED,
        "hard_bounced": WebhookEventType.BOUNCED,
        "soft_bounce": WebhookEventType.SOFT_BOUNCED,
        "soft_bounced": WebhookEventType.SOFT_BOUNCED,
        "complaint": WebhookEventType.COMPLAINED,
        "complained": WebhookEventType.COMPLAINED,
        "spam_complaint": WebhookEventType.COMPLAINED,
        "feedback_loop": WebhookEventType.COMPLAINED,
        "fbl_complaint": WebhookEventType.COMPLAINED,
        "unsubscribed": WebhookEventType.UNSUBSCRIBED,
        "unsubscribe": WebhookEventType.UNSUBSCRIBED,
        "dropped": WebhookEventType.DROPPED,
        "drop": WebhookEventType.DROPPED,
        "deferred": WebhookEventType.DEFERRED,
        "defer": WebhookEventType.DEFERRED
    }

    def __init__(self, secret_key: str = None, db: Database = None):
        """
        Initialize webhook handler

        Args:
            secret_key: Webhook signature secret (for verification)
        """
        self.secret_key = secret_key or settings.webhook_secret
        self.db = db or get_database()
        self._callbacks: dict[WebhookEventType, list[Callable]] = {}
        self._event_queue: queue.Queue = queue.Queue(maxsize=10000)
        self._processing_thread: threading.Thread | None = None
        self._running = False
        self._processed_count = 0
        self._error_count = 0
        self._stats_lock = threading.Lock()

        # Register default callbacks
        self._register_default_callbacks()

        logger.info("BOB Webhook Handler initialized")

    def _register_default_callbacks(self):
        """Register default event callbacks.

        Callback exceptions propagate to ``_dispatch_outbox_event`` so the
        durable ``webhook_outbox`` can retry transient failures and move
        persistently failing callbacks to ``dead_letter``.
        """
        # Analytics integration
        def update_analytics(event: WebhookEvent):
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
            elif event.type == WebhookEventType.COMPLAINED:
                analytics.track_complained(event.job_id, event.recipient, event.campaign_id, event.complaint_type)
            elif event.type == WebhookEventType.UNSUBSCRIBED:
                analytics.track_unsubscribed(event.job_id, event.recipient, event.campaign_id)
            elif event.type == WebhookEventType.DROPPED:
                analytics.track_failed(event.job_id, event.recipient, event.campaign_id, "dropped")

        for event_type in WebhookEventType:
            self.register_callback(event_type, update_analytics)

        # Per-job timeline recording (email_events) when event references a local job
        def record_job_timeline(event: WebhookEvent):
            if not event.job_id:
                return
            with self.db.connection() as conn:
                exists = conn.execute(
                    "SELECT 1 FROM email_jobs WHERE id = ?",
                    (event.job_id,),
                ).fetchone()
            if not exists:
                return
            EventRepository(self.db).create(
                EmailEvent(
                    job_id=event.job_id,
                    event_type=event.type.value,
                    timestamp=event.timestamp,
                    recipient=event.recipient,
                    metadata={
                        "webhook_event_id": event.id,
                        "bounce_type": event.bounce_type,
                        "url": event.url,
                    },
                )
            )

        for event_type in WebhookEventType:
            self.register_callback(event_type, record_job_timeline)

        # Campaign integration
        def update_campaign(event: WebhookEvent):
            if not event.campaign_id:
                return

            from .campaigns import get_campaign_manager
            manager = get_campaign_manager()

            status_map = {
                WebhookEventType.SENT: "sent",
                WebhookEventType.DELIVERED: "delivered",
                WebhookEventType.OPENED: "opened",
                WebhookEventType.CLICKED: "clicked",
                WebhookEventType.BOUNCED: "bounced",
                WebhookEventType.SOFT_BOUNCED: "soft_bounced",
                WebhookEventType.COMPLAINED: "complained",
                WebhookEventType.UNSUBSCRIBED: "unsubscribed"
            }

            status = status_map.get(event.type)
            if status:
                manager.update_recipient_status(event.campaign_id, event.recipient, status)

        for event_type in WebhookEventType:
            self.register_callback(event_type, update_campaign)

    # =========================================================================
    # Signature Verification
    # =========================================================================

    def verify_signature(self, payload: bytes, signature: str) -> bool:
        """Verify a ZeptoMail producer signature or the v2 legacy HMAC.

        ZeptoMail sends ``ts=...;s=...;s-algorithm=HmacSHA256``.  The
        provider signs the URL-decoded request value (the part after
        ``data=`` when the body is form encoded) with the webhook
        authentication key and returns a base64 MAC.  The old BOB Mailer
        implementation accepted an unsigned request or a raw-body hex HMAC;
        the latter remains a narrow compatibility path, but never bypasses a
        missing secret or a missing signature.
        """
        if not self.secret_key or not signature or not isinstance(payload, bytes):
            return False

        try:
            signature = signature.strip()
            fields = {}
            if "ts=" in signature and "s=" in signature:
                for part in signature.split(";"):
                    key, separator, value = part.partition("=")
                    if separator:
                        fields[key.strip()] = unquote(value.strip())

                timestamp_ms = int(fields.get("ts", "0"))
                now_ms = int(time.time() * 1000)
                ttl_ms = max(1, settings.webhook_signature_ttl_seconds) * 1000
                if timestamp_ms <= 0 or abs(now_ms - timestamp_ms) > ttl_ms:
                    logger.warning("Webhook signature timestamp is outside the accepted window")
                    return False

                algorithm = fields.get("s-algorithm", "").lower().replace("-", "")
                if algorithm != "hmacsha256":
                    logger.warning("Unsupported webhook signature algorithm")
                    return False

                decoded_body = payload.decode("utf-8")
                if decoded_body.startswith("data="):
                    data_to_sign = unquote_plus(decoded_body.split("=", 1)[1])
                else:
                    data_to_sign = unquote(decoded_body)
                expected = hmac.new(
                    self.secret_key.encode("utf-8"),
                    data_to_sign.encode("utf-8"),
                    hashlib.sha256,
                ).digest()
                received = base64.b64decode(fields.get("s", ""), validate=True)
                return hmac.compare_digest(expected, received)

            # Compatibility for pre-v3 raw-body HMAC signatures is opt-in because
            # raw-body signatures carry no timestamp freshness bound.
            if not settings.webhook_allow_legacy_signature:
                logger.warning("Rejected non-producer webhook signature (legacy fallback disabled)")
                return False

            candidate = unquote(signature)
            expected_hex = hmac.new(
                self.secret_key.encode("utf-8"), payload, hashlib.sha256
            ).hexdigest()
            expected_base64 = base64.b64encode(
                hmac.new(self.secret_key.encode("utf-8"), payload, hashlib.sha256).digest()
            ).decode("ascii")
            return hmac.compare_digest(expected_hex, candidate) or hmac.compare_digest(
                expected_base64, candidate
            )
        except (UnicodeDecodeError, ValueError, TypeError, base64.binascii.Error) as exc:
            logger.warning("Webhook signature verification failed: %s", exc)
            return False

    # =========================================================================
    # Event Parsing
    # =========================================================================

    def parse_event(self, payload: dict[str, Any]) -> WebhookEvent | None:
        """
        Parse webhook payload into event object

        Args:
            payload: Webhook JSON payload

        Returns:
            WebhookEvent or None if parsing fails
        """
        try:
            if not isinstance(payload, dict):
                return None

            # ZeptoMail's documented payload nests the email and event details
            # under event_message/event_data; local tests and other providers
            # commonly send a flatter event object.  Normalize both shapes.
            event_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
            event_message = payload.get("event_message") or event_data.get("event_message") or {}
            email_info = event_message.get("email_info") if isinstance(event_message, dict) else {}
            event_details = payload.get("event_data") or event_data.get("event_data") or {}
            details = event_details.get("details") if isinstance(event_details, dict) else {}
            if not isinstance(email_info, dict):
                email_info = {}
            if not isinstance(details, dict):
                details = {}

            def first_value(*values):
                return next((value for value in values if value not in (None, "")), None)

            def normalize_event_name(value: Any) -> str:
                return str(value or "unknown").strip().lower().replace("-", "_").replace(" ", "_")

            event_name = first_value(
                payload.get("event_name"), event_data.get("event_name"),
                event_data.get("event"), event_data.get("type"),
                event_data.get("event_type"),
            )
            event_type_str = normalize_event_name(event_name)
            event_type = self.EVENT_TYPE_MAP.get(event_type_str)
            if not event_type:
                logger.warning("Unknown webhook event type: %s", event_type_str)
                return None

            def extract_address(value: Any) -> str:
                if isinstance(value, str):
                    return value
                if isinstance(value, dict):
                    nested = value.get("email_address")
                    if nested is not None:
                        return extract_address(nested)
                    candidate = first_value(value.get("address"), value.get("email"))
                    return str(candidate) if candidate is not None else ""
                if isinstance(value, list) and value:
                    return extract_address(value[0])
                return ""

            to_data = first_value(email_info.get("to"), event_data.get("to"))
            if isinstance(to_data, dict):
                to_data = first_value(to_data.get("email_address"), to_data.get("address"))
            recipient = extract_address(first_value(
                event_data.get("recipient"), event_data.get("email"),
                event_data.get("to_email"), event_data.get("address"),
                email_info.get("recipient"),
                to_data,
                details.get("fblFrom"),
            ))

            canonical_payload = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
            event_id = str(first_value(
                payload.get("webhook_request_id"), event_data.get("webhook_request_id"),
                event_data.get("event_id"), event_data.get("id"),
                event_data.get("request_id"), payload.get("request_id"),
            ) or "derived-" + hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest())

            message_id = first_value(
                event_data.get("message_id"), event_data.get("msg_id"),
                event_data.get("mail_id"), email_info.get("email_reference"),
            )
            request_id = first_value(
                event_data.get("request_id"), payload.get("request_id"),
                email_info.get("request_id"),
            )

            client_ref = first_value(
                event_data.get("client_reference"), email_info.get("client_reference"), ""
            )
            job_id = event_data.get("job_id")
            campaign_id = event_data.get("campaign_id")

            # Supported references include campaign:{campaign_id}:{email},
            # job:{job_id}, and the legacy {job_id}:{campaign_id} form.
            if client_ref and ":" in str(client_ref):
                parts = str(client_ref).split(":")
                if parts[0] == "campaign" and len(parts) >= 2:
                    campaign_id = campaign_id or parts[1]
                    # Campaign references use campaign:{campaign_id}:{email}; do
                    # not store the recipient address as a job_id.
                    if not job_id and len(parts) >= 3 and parts[2] and "@" not in parts[2]:
                        job_id = parts[2]
                elif parts[0] == "job" and len(parts) >= 2:
                    job_id = job_id or parts[1]
                elif len(parts) >= 2:
                    job_id = job_id or parts[0]
                    campaign_id = campaign_id or parts[1]
            elif client_ref:
                job_id = job_id or str(client_ref)

            timestamp = first_value(
                event_data.get("timestamp"), payload.get("timestamp"),
                email_info.get("processed_time"), details.get("time"),
                details.get("modified_time"), event_data.get("processed_time"),
                utc_iso(),
            )
            event = WebhookEvent(
                id=event_id,
                type=event_type,
                timestamp=str(timestamp),
                recipient=recipient,
                message_id=message_id,
                request_id=request_id,
                subject=first_value(event_data.get("subject"), email_info.get("subject")),
                job_id=job_id,
                campaign_id=campaign_id,
                raw_payload=payload,
            )

            if event_type in [WebhookEventType.OPENED, WebhookEventType.CLICKED]:
                event.user_agent = first_value(
                    event_data.get("user_agent"), event_data.get("ua"),
                    details.get("browser"), details.get("email_client"),
                )
                event.ip_address = first_value(
                    event_data.get("ip"), event_data.get("ip_address"),
                    details.get("ip"), details.get("ip_address"),
                )
                event.geo_location = event_data.get("geo") or event_data.get("location")

            if event_type == WebhookEventType.CLICKED:
                event.url = first_value(event_data.get("url"), event_data.get("link"), details.get("url"))

            if event_type in [WebhookEventType.BOUNCED, WebhookEventType.SOFT_BOUNCED]:
                bounce_data = event_data.get("bounce", {})
                if not isinstance(bounce_data, dict):
                    bounce_data = {}
                event.bounce_type = first_value(
                    bounce_data.get("type"), event_data.get("bounce_type"),
                    "soft" if event_type == WebhookEventType.SOFT_BOUNCED else "hard",
                )
                event.bounce_code = first_value(bounce_data.get("code"), event_data.get("bounce_code"))
                event.bounce_description = first_value(
                    bounce_data.get("description"), event_data.get("bounce_description"),
                    details.get("diagnostic_message"), details.get("reason"),
                )

            if event_type == WebhookEventType.COMPLAINED:
                event.complaint_type = first_value(
                    event_data.get("complaint_type"), event_data.get("feedback_type"),
                    event_details.get("object") if isinstance(event_details, dict) else None,
                )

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

    def _claim_event(self, event: WebhookEvent) -> bool:
        """Atomically claim an event receipt and persist a durable outbox record."""
        now = utc_iso()
        payload_json = json.dumps(event.raw_payload or event.to_dict(), default=str)
        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute("""
                INSERT OR IGNORE INTO webhook_receipts
                    (event_id, received_at, event_type, recipient)
                VALUES (?, ?, ?, ?)
            """, (event.id, now, event.type.value, event.recipient))
            if cursor.rowcount != 1:
                conn.commit()
                return False
            conn.execute("""
                INSERT OR IGNORE INTO webhook_outbox (
                    event_id, event_type, recipient, payload_json,
                    status, attempts, max_attempts, next_attempt_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', 0, 5, ?, ?, ?)
            """, (event.id, event.type.value, event.recipient, payload_json, now, now, now))
            conn.commit()
            return True

    def _release_event(self, event_id: str) -> None:
        """Release a receipt and outbox row when asynchronous admission fails."""
        with self.db.connection() as conn:
            conn.execute("DELETE FROM webhook_outbox WHERE event_id = ?", (event_id,))
            conn.execute("DELETE FROM webhook_receipts WHERE event_id = ?", (event_id,))
            conn.commit()

    def _mark_outbox_succeeded(self, event_id: str) -> None:
        now = utc_iso()
        with self.db.connection() as conn:
            conn.execute("""
                UPDATE webhook_outbox
                SET status = 'succeeded', attempts = attempts + 1,
                    last_error = NULL, updated_at = ?, completed_at = ?
                WHERE event_id = ?
            """, (now, now, event_id))
            conn.commit()

    def _mark_outbox_failed(self, event_id: str, error_msg: str) -> str:
        now_dt = utc_now()
        now = utc_iso(now_dt)
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT attempts, max_attempts FROM webhook_outbox WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            attempts = (int(row["attempts"]) if row else 0) + 1
            max_attempts = int(row["max_attempts"]) if row else 5
            if attempts >= max_attempts:
                status = "dead_letter"
                next_at = None
            else:
                status = "pending"
                backoff_seconds = min(300, 5 * (2 ** (attempts - 1)))
                next_at = utc_iso(now_dt + timedelta(seconds=backoff_seconds))
            conn.execute("""
                UPDATE webhook_outbox
                SET status = ?, attempts = ?, next_attempt_at = ?,
                    last_error = ?, updated_at = ?
                WHERE event_id = ?
            """, (status, attempts, next_at, error_msg[:1000], now, event_id))
            conn.commit()
            return status

    def process_outbox(self, limit: int = 50) -> dict[str, int]:
        """Drain due pending webhook outbox rows with durable retry/DLQ transitions."""
        now = utc_iso()
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT event_id, payload_json
                FROM webhook_outbox
                WHERE status = 'pending'
                AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                ORDER BY created_at ASC
                LIMIT ?
            """, (now, limit)).fetchall()

        summary = {"processed": 0, "succeeded": 0, "retried": 0, "dead_letter": 0}
        for row in rows:
            summary["processed"] += 1
            try:
                payload = json.loads(row["payload_json"])
            except json.JSONDecodeError as exc:
                state = self._mark_outbox_failed(row["event_id"], f"corrupt payload: {exc}")
                summary["dead_letter" if state == "dead_letter" else "retried"] += 1
                continue

            event = self.parse_event(payload)
            if event is None:
                state = self._mark_outbox_failed(row["event_id"], "unparseable outbox payload")
                summary["dead_letter" if state == "dead_letter" else "retried"] += 1
                continue
            event.id = row["event_id"]

            ok = self._process_event(event)
            if ok:
                summary["succeeded"] += 1
            else:
                with self.db.connection() as conn:
                    st = conn.execute(
                        "SELECT status FROM webhook_outbox WHERE event_id = ?",
                        (row["event_id"],),
                    ).fetchone()
                if st and st["status"] == "dead_letter":
                    summary["dead_letter"] += 1
                else:
                    summary["retried"] += 1
        return summary

    def get_outbox_stats(self) -> dict[str, int]:
        """Return counts of durable webhook outbox rows by status."""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT status, COUNT(*) AS count
                FROM webhook_outbox
                GROUP BY status
            """).fetchall()
        counts = {"pending": 0, "succeeded": 0, "dead_letter": 0}
        for row in rows:
            counts[row["status"]] = int(row["count"])
        counts["total"] = sum(v for k, v in counts.items() if k != "total")
        return counts

    def _signature_is_valid(
        self,
        payload: dict[str, Any],
        signature: str | None,
        raw_body: bytes | None,
    ) -> bool:
        if not settings.webhook_require_signature and not self.secret_key:
            return True
        if not signature:
            return False
        body = raw_body or json.dumps(
            payload, sort_keys=True, separators=(",", ":"), default=str
        ).encode("utf-8")
        return self.verify_signature(body, signature)

    def handle(
        self,
        payload: dict[str, Any],
        signature: str = None,
        raw_body: bytes | None = None,
    ) -> dict[str, Any]:
        """
        Handle incoming webhook

        Args:
            payload: Webhook JSON payload
            signature: ZeptoMail ``producer-signature`` header
            raw_body: Exact HTTP body used for signature verification

        Returns:
            Response dict
        """
        if not self._signature_is_valid(payload, signature, raw_body):
            logger.warning("Invalid webhook signature")
            return {"success": False, "error": "Invalid signature", "code": "INVALID_SIGNATURE"}

        # Parse event
        event = self.parse_event(payload)
        if not event:
            return {"success": False, "error": "Failed to parse event"}

        if not self._claim_event(event):
            return {
                "success": True,
                "duplicate": True,
                "event_id": event.id,
                "event_type": event.type.value,
            }

        # Attempt immediate dispatch; durable outbox retains pending/DLQ retry state
        dispatched = self._process_event(event)

        return {
            "success": True,
            "event_id": event.id,
            "event_type": event.type.value,
            "outbox_status": "succeeded" if dispatched else "pending_retry",
        }

    def _process_event(self, event: WebhookEvent) -> bool:
        """Process a single event and update durable webhook_outbox state."""
        errors: list[str] = []
        callbacks = self._callbacks.get(event.type, [])

        for callback in callbacks:
            try:
                callback(event)
            except Exception as e:
                errors.append(str(e))
                logger.error(f"Callback error for {event.type.value}: {e}")

        if errors:
            with self._stats_lock:
                self._error_count += 1
            self._mark_outbox_failed(event.id, "; ".join(errors))
            return False

        self._mark_outbox_succeeded(event.id)
        with self._stats_lock:
            self._processed_count += 1
        logger.debug(f"Processed webhook event: {event.type.value} for {event.recipient}")
        return True

    def handle_async(
        self,
        payload: dict[str, Any],
        signature: str = None,
        raw_body: bytes | None = None,
    ) -> dict[str, Any]:
        """
        Queue event for async processing

        Args:
            payload: Webhook JSON payload
            signature: Request signature
        """
        if not self._signature_is_valid(payload, signature, raw_body):
            logger.warning("Invalid webhook signature")
            return {"success": False, "error": "Invalid signature", "code": "INVALID_SIGNATURE"}

        event = self.parse_event(payload)
        if not event:
            return {"success": False, "error": "Failed to parse event"}
        if not self._claim_event(event):
            return {"success": True, "duplicate": True, "event_id": event.id}
        try:
            self._event_queue.put_nowait(event)
        except queue.Full:
            self._release_event(event.id)
            logger.warning("Event queue full, rejecting webhook event")
            return {"success": False, "error": "Webhook queue full", "code": "QUEUE_FULL"}
        return {"success": True, "queued": True, "event_id": event.id}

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

    def get_stats(self) -> dict[str, Any]:
        """Get handler statistics"""
        return {
            "processed_count": self._processed_count,
            "error_count": self._error_count,
            "queue_size": self._event_queue.qsize(),
            "is_running": self._running,
            "outbox": self.get_outbox_stats(),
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

    def __init__(
        self,
        handler: WebhookHandler,
        host: str = None,
        port: int = None,
        max_body_bytes: int = None,
    ):
        self.handler = handler
        self.host = settings.api_host if host is None else host
        self.port = settings.api_port if port is None else port
        self.max_body_bytes = settings.api_max_body_bytes if max_body_bytes is None else max_body_bytes
        self._server = None

    def start(self):
        """Start webhook server"""
        from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
        import json

        handler = self.handler

        class WebhookHTTPHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path == '/webhook':
                    try:
                        content_length = int(self.headers.get('Content-Length', 0))
                    except ValueError:
                        content_length = -1
                    if content_length < 0 or content_length > self.server.max_body_bytes:
                        self.send_response(413)
                        self.end_headers()
                        return
                    body = self.rfile.read(content_length)

                    try:
                        decoded = unquote_plus(body.decode('utf-8'))
                        if decoded.startswith('data='):
                            decoded = decoded.split('=', 1)[1]
                        payload = json.loads(decoded)
                        signature = self.headers.get('producer-signature') or self.headers.get(
                            'X-Webhook-Signature', ''
                        )

                        result = handler.handle(payload, signature, raw_body=body)

                        self.send_response(200 if result['success'] else 400)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', str(len(json.dumps(result).encode('utf-8'))))
                        self.end_headers()
                        self.wfile.write(json.dumps(result).encode())
                    except Exception as e:
                        logger.warning("Webhook request rejected: %s", e)
                        self.send_response(400)
                        self.send_header('Content-Type', 'application/json')
                        self.end_headers()
                        self.wfile.write(json.dumps({
                            "success": False,
                            "error": "Invalid webhook request",
                            "code": "INVALID_REQUEST",
                        }).encode())
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format, *args):
                logger.debug(f"Webhook request: {args}")

        self._server = ThreadingHTTPServer((self.host, self.port), WebhookHTTPHandler)
        self.port = self._server.server_address[1]
        self._server.max_body_bytes = self.max_body_bytes
        logger.info("Webhook server started on %s:%s", self.host, self.port)
        self._server.serve_forever()

    def stop(self):
        """Stop webhook server"""
        if self._server:
            self._server.shutdown()


# =============================================================================
# Global Instance
# =============================================================================

_webhook_handler: WebhookHandler | None = None


def get_webhook_handler() -> WebhookHandler:
    """Get global webhook handler instance"""
    global _webhook_handler
    if _webhook_handler is None:
        _webhook_handler = WebhookHandler()
    return _webhook_handler
