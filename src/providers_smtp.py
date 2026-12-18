"""
BOB Mailer - Standard SMTP Provider Adapter
Break Ordinary Boundaries

Zero-dependency stdlib SMTP adapter implementing the EmailProvider contract.
Enables routing through Mailpit (offline local dev), Postal, KumoMTA,
Postfix, Amazon SES SMTP, or any standard RFC 5321 relay without modifying
queue, worker, campaign, or API code.
"""

from __future__ import annotations

import base64
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import html as html_utils
import logging
import smtplib
import ssl
import time
from typing import Any

from .config import settings
from .exceptions import ValidationError
from .sanitize import sanitize_email_request

logger = logging.getLogger(__name__)


class SMTPMailer:
    """Provider-neutral SMTP adapter conforming to ``EmailProvider``."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool | None = None,
        use_ssl: bool | None = None,
        timeout: float | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
    ):
        self.host = (host or settings.smtp_host or "").strip()
        self.port = int(settings.smtp_port if port is None else port)
        self.username = settings.smtp_username if username is None else username
        self.password = settings.smtp_password if password is None else password
        self.use_tls = settings.smtp_use_tls if use_tls is None else use_tls
        self.use_ssl = settings.smtp_use_ssl if use_ssl is None else use_ssl
        self.timeout = float(settings.smtp_timeout if timeout is None else timeout)
        self.from_email = from_email or settings.smtp_from_email or settings.zeptomail_from_email
        self.from_name = from_name or settings.smtp_from_name or settings.zeptomail_from_name

        if not self.host:
            raise ValueError("SMTP_HOST must be configured when EMAIL_PROVIDER=smtp")

    def _build_message(
        self,
        *,
        to: list[str],
        subject: str,
        html: str,
        text: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        reply_to: str | None = None,
        client_reference: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        list_unsubscribe: str | None = None,
        list_unsubscribe_post: bool = False,
    ) -> tuple[EmailMessage, str, list[str]]:
        sender_addr = from_email or self.from_email
        sender_name = from_name or self.from_name
        msg = EmailMessage()
        msg["From"] = formataddr((sender_name, sender_addr)) if sender_name else sender_addr
        msg["To"] = ", ".join(to)
        if cc:
            msg["Cc"] = ", ".join(cc)
        msg["Subject"] = subject
        if reply_to:
            msg["Reply-To"] = reply_to

        domain = sender_addr.split("@", 1)[1] if "@" in sender_addr else "localhost"
        message_id = make_msgid(domain=domain)
        msg["Message-ID"] = message_id

        if client_reference:
            msg["X-BOB-Client-Reference"] = client_reference
        if list_unsubscribe:
            msg["List-Unsubscribe"] = list_unsubscribe
            if list_unsubscribe_post:
                msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

        plain_body = text or "View this email in an HTML-capable client."
        msg.set_content(plain_body, subtype="plain", charset="utf-8")
        msg.add_alternative(html, subtype="html", charset="utf-8")

        for att in attachments or []:
            raw_content = att.get("content", "")
            if isinstance(raw_content, str):
                payload_bytes = base64.b64decode(raw_content)
            else:
                payload_bytes = bytes(raw_content)
            mime_type = str(att.get("mime_type") or "application/octet-stream")
            maintype, _, subtype = mime_type.partition("/")
            msg.add_attachment(
                payload_bytes,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=att.get("name", "attachment"),
            )

        envelope_recipients = list(to) + list(cc or []) + list(bcc or [])
        return msg, message_id, envelope_recipients

    def send(
        self,
        to: str | list[str],
        subject: str,
        html: str,
        text: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        reply_to: str | None = None,
        track_clicks: bool | None = None,
        track_opens: bool | None = None,
        client_reference: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        list_unsubscribe: str | None = None,
        list_unsubscribe_post: bool = False,
        retry: bool = False,
    ) -> dict[str, Any]:
        """Submit one email through the configured SMTP server."""
        validation = sanitize_email_request(
            to=to,
            subject=subject,
            html=html,
            text=text,
            cc=cc,
            bcc=bcc,
            attachments=attachments,
            from_email=from_email,
            from_name=from_name,
            reply_to=reply_to,
            client_reference=client_reference,
        )
        if not validation.valid:
            raise ValidationError(
                "Invalid email request",
                field="email_request",
                errors=validation.errors,
                warnings=validation.warnings,
            )

        clean = validation.value
        clean_to = clean["to"]
        clean_subject = clean["subject"]
        clean_text = clean.get("text", text)
        clean_html = clean.get("html") or f"<p>{html_utils.escape(clean_text or '')}</p>"

        msg, message_id, envelope_recipients = self._build_message(
            to=clean_to,
            subject=clean_subject,
            html=clean_html,
            text=clean_text,
            from_email=clean.get("from_email", from_email),
            from_name=clean.get("from_name", from_name),
            cc=clean.get("cc"),
            bcc=clean.get("bcc"),
            reply_to=clean.get("reply_to", reply_to),
            client_reference=clean.get("client_reference", client_reference),
            attachments=clean.get("attachments"),
            list_unsubscribe=list_unsubscribe,
            list_unsubscribe_post=list_unsubscribe_post,
        )

        sender_addr = clean.get("from_email", from_email) or self.from_email

        try:
            client = self._connect()
            try:
                refused = client.send_message(msg, from_addr=sender_addr, to_addrs=envelope_recipients)
            finally:
                try:
                    client.quit()
                except Exception:
                    client.close()

            if refused:
                return {
                    "success": False,
                    "status_code": 550,
                    "request_id": message_id,
                    "message": f"SMTP server refused recipients: {list(refused.keys())}",
                    "data": {"refused": {k: list(v) for k, v in refused.items()}},
                    "error": "recipients_refused",
                }

            return {
                "success": True,
                "status_code": 250,
                "request_id": message_id,
                "message": "SMTP server accepted message",
                "data": {"host": self.host, "port": self.port, "message_id": message_id},
                "error": None,
            }
        except smtplib.SMTPResponseException as exc:
            smtp_code = int(exc.smtp_code or 500)
            # Map SMTP permanent 5xx errors to HTTP-style 400 so worker fast-fails
            # non-retryable permanent rejections while retrying transient 4xx SMTP codes.
            mapped_status = 400 if 500 <= smtp_code < 600 else 503
            err_text = exc.smtp_error.decode("utf-8", errors="replace") if isinstance(exc.smtp_error, bytes) else str(exc.smtp_error)
            return {
                "success": False,
                "status_code": mapped_status,
                "request_id": None,
                "message": f"SMTP {smtp_code}: {err_text}",
                "data": {"smtp_code": smtp_code},
                "error": err_text,
            }
        except Exception as exc:
            logger.error("SMTP submission failed: %s", exc)
            return {
                "success": False,
                "status_code": 0,
                "request_id": None,
                "message": str(exc),
                "data": None,
                "error": str(exc),
            }

    def _connect(self) -> smtplib.SMTP:
        if self.use_ssl:
            context = ssl.create_default_context()
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                self.host, self.port, timeout=self.timeout, context=context
            )
        else:
            client = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            if self.use_tls:
                client.starttls(context=ssl.create_default_context())
        if self.username:
            client.login(self.username, self.password)
        return client

    def send_batch(
        self,
        emails: list[dict[str, Any]],
        delay_between: float = 0.0,
    ) -> list[dict[str, Any]]:
        results = []
        for idx, item in enumerate(emails):
            results.append(self.send(**item))
            if idx < len(emails) - 1 and delay_between > 0:
                time.sleep(delay_between)
        return results

    def test_connection(self) -> dict[str, Any]:
        """Report SMTP configuration readiness without sending an email."""
        return {
            "success": bool(self.host and self.port > 0),
            "endpoint": f"smtp://{self.host}:{self.port}",
            "api_url": f"smtp://{self.host}:{self.port}",
            "from_email": self.from_email,
            "from_name": self.from_name,
            "api_key_set": bool(self.username),
            "use_tls": self.use_tls,
            "use_ssl": self.use_ssl,
        }


__all__ = ["SMTPMailer"]
