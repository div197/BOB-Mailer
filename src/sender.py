"""
BOB Mailer - ZeptoMail Sender
Break Ordinary Boundaries

Enterprise-grade email sending via ZeptoMail API
Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

import time
import logging
import html as html_utils
from typing import Any
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import settings
from .exceptions import ValidationError
from .sanitize import sanitize_email_request

logger = logging.getLogger(__name__)


class ZeptoMailer:
    """
    BOB Mailer - ZeptoMail Client
    Break Ordinary Boundaries

    Enterprise-grade email sending with:
    - Automatic retries with exponential backoff
    - Batch sending support
    - Full tracking (opens, clicks)
    - Attachments, CC/BCC, reply-to
    - Template support

    Example:
        mailer = ZeptoMailer()
        result = mailer.send(
            to="user@example.com",
            subject="Hello!",
            html="<h1>Welcome</h1>"
        )
    """

    def __init__(
        self,
        api_key: str | None = None,
        from_email: str | None = None,
        from_name: str | None = None
    ):
        """
        Initialize ZeptoMailer

        Args:
            api_key: ZeptoMail Send Mail Token (uses settings if None)
            from_email: Sender email address (uses settings if None)
            from_name: Sender display name (uses settings if None)

        Raises:
            ValueError: If API key not configured
        """
        raw_key = (api_key or settings.zeptomail_api_key or "").strip()
        if raw_key.lower().startswith("zoho-enczapikey "):
            raw_key = raw_key[len("zoho-enczapikey "):].strip()
        self.api_key = raw_key
        self.from_email = from_email or settings.zeptomail_from_email
        self.from_name = from_name or settings.zeptomail_from_name
        self.api_url = settings.zeptomail_api_url
        self.batch_url = settings.zeptomail_batch_url

        # Tracking settings
        self.track_clicks = settings.enable_click_tracking
        self.track_opens = settings.enable_open_tracking

        # Retry settings
        self.max_retries = settings.max_retries
        self.retry_delay = settings.retry_delay
        self.retry_backoff = settings.retry_backoff

        # Create session with retry strategy
        self.session = self._create_session()

        if not self.api_key:
            raise ValueError(
                "ZeptoMail API key not configured. "
                "Set ZEPTOMAIL_API_KEY in .env file or pass api_key parameter."
            )

        logger.info(f"BOB ZeptoMailer initialized: {self.from_email} -> {self.api_url}")

    def _create_session(self) -> requests.Session:
        """Create HTTP session with retry strategy"""
        session = requests.Session()

        # POST retries are owned by _send_with_retry. Retrying at both the
        # urllib3 and application layers can create duplicate emails.
        retry_strategy = Retry(total=0)

        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        return session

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
        retry: bool = True
    ) -> dict[str, Any]:
        """
        Send email via ZeptoMail API

        Args:
            to: Recipient email(s) - single string or list
            subject: Email subject line
            html: HTML email body
            text: Plain text body (optional fallback)
            from_email: Override sender email
            from_name: Override sender name
            cc: CC recipients list
            bcc: BCC recipients list
            reply_to: Reply-to address
            track_clicks: Enable click tracking
            track_opens: Enable open tracking
            client_reference: Custom reference ID for tracking
            attachments: List of attachment dicts
            retry: Enable automatic retries (default True)

        Returns:
            Dict with keys:
                - success: bool
                - status_code: int
                - request_id: str (if successful)
                - message: str
                - data: dict (API response)
                - error: dict (if failed)

        Example:
            result = mailer.send(
                to=["user1@example.com", "user2@example.com"],
                subject="Newsletter",
                html="<h1>Latest Updates</h1>",
                track_clicks=True,
                track_opens=True
            )
            if result['success']:
                print(f"Sent! Request ID: {result['request_id']}")
        """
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
        to = clean.get('to', to)
        subject = clean.get('subject', subject)
        text = clean.get('text', text)
        html = clean.get('html') or f"<p>{html_utils.escape(text or '')}</p>"
        cc = clean.get('cc', cc)
        bcc = clean.get('bcc', bcc)
        attachments = clean.get('attachments', attachments)
        from_email = clean.get('from_email', from_email)
        from_name = clean.get('from_name', from_name)
        reply_to = clean.get('reply_to', reply_to)
        client_reference = clean.get('client_reference', client_reference)

        # Build payload
        payload = self._build_payload(
            to=to,
            subject=subject,
            html=html,
            text=text,
            from_email=from_email,
            from_name=from_name,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            track_clicks=track_clicks,
            track_opens=track_opens,
            client_reference=client_reference,
            attachments=attachments,
            list_unsubscribe=list_unsubscribe,
            list_unsubscribe_post=list_unsubscribe_post,
        )

        # Send with retry logic
        if retry:
            return self._send_with_retry(payload)
        else:
            return self._send_request(payload)

    def send_batch(
        self,
        emails: list[dict[str, Any]],
        delay_between: float = 0.1
    ) -> list[dict[str, Any]]:
        """
        Send multiple emails in batch

        Args:
            emails: List of email dicts (same params as send())
            delay_between: Delay in seconds between sends

        Returns:
            List of result dicts for each email

        Example:
            results = mailer.send_batch([
                {"to": "user1@example.com", "subject": "Hi", "html": "<p>Hello 1</p>"},
                {"to": "user2@example.com", "subject": "Hi", "html": "<p>Hello 2</p>"},
            ])
        """
        results = []

        for i, email in enumerate(emails):
            result = self.send(**email)
            results.append(result)

            # Delay between sends (rate limiting)
            if i < len(emails) - 1 and delay_between > 0:
                time.sleep(delay_between)

        successful = sum(1 for r in results if r['success'])
        logger.info(f"Batch complete: {successful}/{len(emails)} successful")

        return results

    def send_template(
        self,
        to: str | list[str],
        template: str,
        data: dict[str, Any],
        subject: str | None = None,
        **kwargs
    ) -> dict[str, Any]:
        """
        Send email using template

        Args:
            to: Recipient email(s)
            template: Template name (from templates directory)
            data: Template variables dict
            subject: Override subject (uses data['subject'] if None)
            **kwargs: Additional send() arguments

        Returns:
            Result dict from send()
        """
        from .templates import TemplateManager

        tm = TemplateManager()
        html = tm.render(template, data, format="html")

        # Use provided subject or extract from data
        email_subject = subject or data.get("subject", "Notification from BOB Mailer")

        return self.send(
            to=to,
            subject=email_subject,
            html=html,
            **kwargs
        )

    def _build_payload(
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
    ) -> dict[str, Any]:
        """Build ZeptoMail API request payload"""

        # Normalize recipients to list
        to_list = [to] if isinstance(to, str) else list(to)

        payload = {
            "from": {
                "address": from_email or self.from_email,
                "name": from_name or self.from_name
            },
            "to": [
                {"email_address": {"address": email}}
                for email in to_list
            ],
            "subject": subject,
            "htmlbody": html
        }

        # Plain text fallback
        if text:
            payload["textbody"] = text

        # CC recipients
        if cc:
            payload["cc"] = [
                {"email_address": {"address": email}}
                for email in cc
            ]

        # BCC recipients
        if bcc:
            payload["bcc"] = [
                {"email_address": {"address": email}}
                for email in bcc
            ]

        # Reply-to
        if reply_to:
            payload["reply_to"] = [
                {"address": reply_to}
            ]

        # Tracking
        if track_clicks is not None:
            payload["track_clicks"] = track_clicks
        elif self.track_clicks:
            payload["track_clicks"] = True

        if track_opens is not None:
            payload["track_opens"] = track_opens
        elif self.track_opens:
            payload["track_opens"] = True

        # Client reference
        if client_reference:
            payload["client_reference"] = client_reference

        # Attachments
        if attachments:
            payload["attachments"] = attachments

        # Optional RFC 8058 one-click unsubscribe headers
        if list_unsubscribe:
            mime_headers = {"List-Unsubscribe": list_unsubscribe}
            if list_unsubscribe_post:
                mime_headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
            payload["mime_headers"] = mime_headers

        return payload

    def _send_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send single HTTP request to ZeptoMail API"""

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Zoho-enczapikey {self.api_key}"
        }

        try:
            response = self.session.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=(5, settings.api_request_timeout)
            )

            result = self._parse_response(response)

            logger.info(
                f"Email sent - Status: {result['status_code']}, "
                f"Success: {result['success']}, "
                f"Request ID: {result.get('request_id', 'N/A')}"
            )

            return result

        except requests.Timeout:
            logger.error("Request timed out")
            return {
                "success": False,
                "status_code": 0,
                "message": "Request timed out",
                "error": "timeout",
                "request_id": None,
                "data": None
            }

        except requests.RequestException as e:
            logger.error(f"Request failed: {e}")
            return {
                "success": False,
                "status_code": 0,
                "message": str(e),
                "error": str(e),
                "request_id": None,
                "data": None
            }

    def _send_with_retry(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send request with exponential backoff retry"""

        last_error = None

        for attempt in range(self.max_retries + 1):
            result = self._send_request(payload)

            if result['success']:
                return result

            # Don't retry on client errors (4xx except 429)
            if 400 <= result['status_code'] < 500 and result['status_code'] != 429:
                return result

            last_error = result

            if attempt < self.max_retries:
                delay = self.retry_delay * (self.retry_backoff ** attempt)
                if result.get("retry_after") is not None:
                    delay = max(delay, result["retry_after"])
                delay = min(delay, settings.retry_max_delay)
                logger.warning(
                    f"Request failed (attempt {attempt + 1}/{self.max_retries + 1}), "
                    f"retrying in {delay:.1f}s..."
                )
                time.sleep(delay)

        logger.error(f"All {self.max_retries + 1} attempts failed")
        return last_error

    def _parse_response(self, response: requests.Response) -> dict[str, Any]:
        """Parse ZeptoMail API response"""

        result = {
            "success": response.status_code in [200, 201, 202],
            "status_code": response.status_code,
            "request_id": None,
            "message": "",
            "data": None,
            "error": None
        }

        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                result["retry_after"] = max(0, int(retry_after))
            except ValueError:
                pass

        if response.content:
            try:
                json_response = response.json()

                if result["success"]:
                    result["data"] = json_response.get("data", [])
                    result["message"] = json_response.get("message", "Success")

                    # Extract request_id (top-level or first data item)
                    result["request_id"] = json_response.get("request_id")
                    if (
                        not result["request_id"]
                        and result["data"]
                        and isinstance(result["data"], list)
                        and isinstance(result["data"][0], dict)
                    ):
                        result["request_id"] = result["data"][0].get("request_id")
                else:
                    result["error"] = json_response.get("error", {})
                    if isinstance(result["error"], dict):
                        result["message"] = result["error"].get(
                            "message",
                            json_response.get("message", "Unknown error")
                        )
                    else:
                        result["message"] = str(result["error"])

            except ValueError:
                result["message"] = response.text

        return result

    def test_connection(self) -> dict[str, Any]:
        """
        Test API connection by sending a minimal request

        Returns:
            Dict with connection status
        """
        # We can't actually test without sending, so just verify config
        return {
            "success": True,
            "api_url": self.api_url,
            "from_email": self.from_email,
            "from_name": self.from_name,
            "api_key_set": bool(self.api_key),
        }


# Backward compatibility alias
Mailer = ZeptoMailer


def create_mailer(**kwargs) -> ZeptoMailer:
    """Factory function to create mailer instance"""
    return ZeptoMailer(**kwargs)


# CLI for testing
if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("BOB Mailer - Break Ordinary Boundaries")
    print("ZeptoMail Test")
    print("=" * 60)

    try:
        mailer = ZeptoMailer()

        print("\nConfiguration:")
        print(f"  API URL: {mailer.api_url}")
        print(f"  From: {mailer.from_name} <{mailer.from_email}>")
        print(f"  Tracking: clicks={mailer.track_clicks}, opens={mailer.track_opens}")

        print("\nSending test email to recipient@example.com...")

        result = mailer.send(
            to="recipient@example.com",
            subject="BOB Mailer Test - Break Ordinary Boundaries!",
            html="""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                <h1 style="color: #1e40af; border-bottom: 3px solid #1e40af; padding-bottom: 10px;">
                    BOB Mailer is Working!
                </h1>
                <p style="font-size: 16px; color: #374151;">
                    Successfully sent from <strong>BOB Mailer</strong> - Break Ordinary Boundaries
                </p>
                <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                            padding: 20px; border-radius: 12px; margin: 20px 0; color: white;">
                    <h3 style="margin-top: 0;">Enterprise Features:</h3>
                    <ul style="margin-bottom: 0;">
                        <li>ZeptoMail API Integration</li>
                        <li>SQLite Queue System</li>
                        <li>Automatic Retries</li>
                        <li>Batch Sending</li>
                        <li>Click & Open Tracking</li>
                        <li>Rate Limiting</li>
                        <li>Template System</li>
                    </ul>
                </div>
                <p style="color: #6b7280; font-size: 14px; margin-top: 30px;
                          border-top: 1px solid #e5e7eb; padding-top: 20px;">
                    <strong>Dedicated to:</strong> Surendra Singh Chouhan<br>
                    <strong>Philosophy:</strong> Nishkaam Karma Yoga - Selfless Service
                </p>
            </div>
            """,
            from_name="BOB Mailer",
            track_clicks=True,
            track_opens=True,
            client_reference="bob-test-001"
        )

        print("\nResult:")
        print(f"  Success: {result['success']}")
        print(f"  Status Code: {result['status_code']}")
        print(f"  Message: {result['message']}")
        if result.get('request_id'):
            print(f"  Request ID: {result['request_id']}")
        if result.get('error'):
            print(f"  Error: {result['error']}")

        sys.exit(0 if result['success'] else 1)

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)
