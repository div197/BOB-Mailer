"""
State-of-the-Art ZeptoMail Email Sender
Optimized exclusively for ZeptoMail API (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

import logging
from typing import List, Dict, Any, Optional, Union
import requests
from .config import settings

# Configure logging
logging.basicConfig(level=getattr(logging, settings.log_level))
logger = logging.getLogger(__name__)


class ZeptoMailer:
    """
    State-of-the-Art ZeptoMail Email Client

    Optimized exclusively for ZeptoMail transactional email API.
    Supports all advanced features: attachments, tracking, CC/BCC, etc.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None
    ):
        """
        Initialize ZeptoMailer

        Args:
            api_key: ZeptoMail Send Mail Token (auto-loaded from settings if None)
            from_email: Sender email (auto-loaded from settings if None)
            from_name: Sender name (auto-loaded from settings if None)
        """
        self.api_key = api_key or settings.zepomail_api_key
        self.from_email = from_email or settings.zepomail_from_email
        self.from_name = from_name or settings.zepomail_from_name
        self.api_url = settings.zepomail_api_url

        # Default tracking settings
        self.track_clicks = settings.enable_click_tracking
        self.track_opens = settings.enable_open_tracking

        if not self.api_key:
            raise ValueError(
                "ZeptoMail API key not configured. "
                "Set ZEPOMAIL_API_KEY in .env file or pass api_key parameter."
            )

        logger.info(f"ZeptoMailer initialized for {self.from_email}")

    def send(
        self,
        to: Union[str, List[str]],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
        track_clicks: Optional[bool] = None,
        track_opens: Optional[bool] = None,
        client_reference: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Send email via ZeptoMail API

        Args:
            to: Recipient email(s) - single email or list
            subject: Email subject line
            html: HTML email body
            text: Plain text email body (optional fallback)
            from_email: Override sender email (optional)
            from_name: Override sender name (optional)
            cc: CC recipients (optional)
            bcc: BCC recipients (optional)
            reply_to: Reply-to address (optional)
            track_clicks: Enable click tracking (optional)
            track_opens: Enable open tracking (optional)
            client_reference: Unique reference for tracking (optional)
            attachments: List of attachments (optional)

        Returns:
            Response dict with status and details

        Example:
            ```python
            mailer = ZeptoMailer()
            result = mailer.send(
                to="student@example.com",
                subject="Welcome to ABC Steps",
                html="<h1>Welcome!</h1><p>Your account is ready.</p>"
            )
            print(result['success'])  # True if sent successfully
            ```
        """
        # Build payload according to ZeptoMail API spec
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
            attachments=attachments
        )

        # Send request
        return self._send_request(payload)

    def _build_payload(
        self,
        to: Union[str, List[str]],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
        track_clicks: Optional[bool] = None,
        track_opens: Optional[bool] = None,
        client_reference: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Build ZeptoMail API payload"""

        # Normalize recipients
        to_list = [to] if isinstance(to, str) else to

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

        # Add CC recipients
        if cc:
            payload["cc"] = [
                {"email_address": {"address": email}}
                for email in cc
            ]

        # Add BCC recipients
        if bcc:
            payload["bcc"] = [
                {"email_address": {"address": email}}
                for email in bcc
            ]

        # Add reply-to
        if reply_to:
            payload["reply_to"] = [
                {"email_address": {"address": reply_to}}
            ]

        # Add tracking
        if track_clicks is not None:
            payload["track_clicks"] = track_clicks
        elif self.track_clicks:
            payload["track_clicks"] = True

        if track_opens is not None:
            payload["track_opens"] = track_opens
        elif self.track_opens:
            payload["track_opens"] = True

        # Add client reference
        if client_reference:
            payload["client_reference"] = client_reference

        # Add attachments
        if attachments:
            payload["attachments"] = attachments

        return payload

    def _send_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Send HTTP request to ZeptoMail API"""

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"zoho-enczapikey {self.api_key}"
        }

        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=30
            )

            # Parse response
            result = {
                "status_code": response.status_code,
                "success": response.status_code in [200, 201, 202],
                "request_id": None,
                "message": "",
                "data": None,
                "error": None
            }

            if response.content:
                try:
                    json_response = response.json()

                    # Success response
                    if result["success"]:
                        result["data"] = json_response.get("data", [])
                        result["message"] = json_response.get("message", "Success")
                        # Extract request_id from data
                        if result["data"]:
                            result["request_id"] = result["data"][0].get("request_id")
                    else:
                        # Error response
                        result["error"] = json_response.get("error", {})
                        result["message"] = result["error"].get("message", "Unknown error")
                except ValueError:
                    result["message"] = response.text

            logger.info(
                f"Email sent - Status: {result['status_code']}, "
                f"Success: {result['success']}, "
                f"Request ID: {result.get('request_id')}"
            )

            return result

        except requests.RequestException as e:
            logger.error(f"Request failed: {e}")
            return {
                "status_code": 0,
                "success": False,
                "message": str(e),
                "error": str(e)
            }

    def send_template(
        self,
        to: Union[str, List[str]],
        template: str,
        data: Dict[str, Any],
        **kwargs
    ) -> Dict[str, Any]:
        """
        Send email using template

        Args:
            to: Recipient email(s)
            template: Template name (must exist in templates/)
            data: Template variables
            **kwargs: Additional arguments passed to send()

        Returns:
            Response dict
        """
        from .templates import TemplateManager

        tm = TemplateManager()
        html = tm.render(template, data, format="html")

        # Extract subject from data
        subject = data.get("subject", "Notification from ABC Steps")

        return self.send(
            to=to,
            subject=subject,
            html=html,
            **kwargs
        )


# Alias for backward compatibility
Mailer = ZeptoMailer


# CLI for testing
if __name__ == "__main__":
    import sys

    # Create mailer instance
    mailer = ZeptoMailer()

    # Test email
    print("🧪 Sending test email via ZeptoMail...")
    result = mailer.send(
        to="recipient@example.com",
        subject="✅ BOB Mailer - State of the Art!",
        html="""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h1 style="color: #1e40af;">BOB Mailer is Working!</h1>
            <p>Successfully sent from <strong>BOB Mailer</strong> system.</p>
            <div style="background: #f3f4f6; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <h3 style="margin-top: 0;">✨ Features:</h3>
                <ul style="color: #4b5563;">
                    <li>✅ ZeptoMail API integration</li>
                    <li>✅ Click tracking enabled</li>
                    <li>✅ Open tracking enabled</li>
                    <li>✅ State-of-the-art architecture</li>
                    <li>✅ Ready for NCERT Classes integration</li>
                </ul>
            </div>
            <p style="color: #6b7280; font-size: 14px;">
                Dedicated to: Surendra Singh Chouhan<br>
                Philosophy: Nishkaam Karma Yoga 🙏
            </p>
        </div>
        """,
        from_name="Divyanshu (BOB-Suru)",
        track_clicks=True,
        track_opens=True,
        client_reference="test-001"
    )

    print(f"\n📊 Result:")
    print(f"Status Code: {result['status_code']}")
    print(f"Success: {result['success']}")
    print(f"Message: {result['message']}")
    if result.get('request_id'):
        print(f"Request ID: {result['request_id']}")
    if result.get('error'):
        print(f"Error: {result['error']}")
