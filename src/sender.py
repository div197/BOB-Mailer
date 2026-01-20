"""
Email Sender for BOB Mailer

Supports multiple email providers: SendGrid, ZeptoMail, AWS SES, SMTP
"""

import os
from typing import List, Dict, Any, Optional
import requests
from .config import settings


class EmailProvider:
    """Base email provider class"""

    def __init__(self):
        self.from_email = ""
        self.from_name = "ABC Steps"

    def send(
        self,
        to: str | List[str],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send email

        Args:
            to: Recipient email(s)
            subject: Email subject
            html: HTML content
            text: Plain text content (optional)
            from_email: Sender email (optional)
            from_name: Sender name (optional)

        Returns:
            Response dict with status
        """
        raise NotImplementedError


class ZeptoMailProvider(EmailProvider):
    """ZeptoMail email provider"""

    def __init__(self):
        super().__init__()
        self.api_key = settings.zepomail_api_key
        self.from_email = settings.zepomail_from_email or "noreply@example.com"
        self.api_url = "https://api.zeptomail.in/v1.1/email"

    def send(
        self,
        to: str | List[str],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send email via ZeptoMail"""

        if not self.api_key:
            raise ValueError("ZeptoMail API key not configured")

        # Normalize recipients
        if isinstance(to, str):
            to = [to]

        # Build recipient list
        to_list = [
            {"email_address": {"address": email}}
            for email in to
        ]

        # Build payload
        payload = {
            "from": {
                "address": from_email or self.from_email
            },
            "to": to_list,
            "subject": subject,
            "htmlbody": html
        }

        # Add reply-to if name provided
        if from_name:
            payload["from"]["name"] = from_name

        # Send request
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Zoho-enczapikey {self.api_key}"
        }

        response = requests.post(
            self.api_url,
            json=payload,
            headers=headers
        )

        return {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201, 202],
            "response": response.json() if response.content else {},
            "message": response.text
        }


class SendGridProvider(EmailProvider):
    """SendGrid email provider"""

    def __init__(self):
        super().__init__()
        self.api_key = settings.sendgrid_api_key
        self.from_email = settings.sendgrid_from_email
        self.from_name = settings.sendgrid_from_name
        self.api_url = "https://api.sendgrid.com/v3/mail/send"

    def send(
        self,
        to: str | List[str],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send email via SendGrid"""

        if not self.api_key:
            raise ValueError("SendGrid API key not configured")

        # Normalize recipients
        if isinstance(to, str):
            to = [to]

        # Build payload
        payload = {
            "personalizations": [{
                "to": [{"email": email} for email in to],
                "subject": subject
            }],
            "from": {
                "email": from_email or self.from_email,
                "name": from_name or self.from_name
            },
            "content": [
                {"type": "text/html", "value": html}
            ]
        }

        # Add plain text version
        if text:
            payload["content"].append({
                "type": "text/plain",
                "value": text
            })

        # Send request
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        response = requests.post(
            self.api_url,
            json=payload,
            headers=headers
        )

        return {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201, 202],
            "response": response.json() if response.content else {},
            "message": response.text
        }


class Mailer:
    """Main Mailer class"""

    def __init__(self, provider: Optional[str] = None):
        """
        Initialize mailer

        Args:
            provider: Email provider (auto-detected from settings if None)
        """
        provider = provider or settings.email_provider

        if provider == "zeptomail":
            self.provider = ZeptoMailProvider()
        elif provider == "sendgrid":
            self.provider = SendGridProvider()
        else:
            raise ValueError(f"Unsupported provider: {provider}")

    def send(
        self,
        to: str | List[str],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send email

        Args:
            to: Recipient email(s)
            subject: Email subject
            html: HTML content
            text: Plain text content (optional)
            from_email: Sender email (optional)
            from_name: Sender name (optional)

        Returns:
            Response dict
        """
        return self.provider.send(
            to=to,
            subject=subject,
            html=html,
            text=text,
            from_email=from_email,
            from_name=from_name
        )

    def send_template(
        self,
        to: str | List[str],
        template: str,
        data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Send email using template

        Args:
            to: Recipient email(s)
            template: Template name
            data: Template data

        Returns:
            Response dict
        """
        from .templates import TemplateManager

        tm = TemplateManager()
        html = tm.render(template, data, format="html")
        text = tm.render(template, data, format="text")

        # Extract subject from data
        subject = data.get("subject", "Notification from ABC Steps")

        return self.send(to=to, subject=subject, html=html, text=text)


# CLI for testing
if __name__ == "__main__":
    import sys

    # Test email
    mailer = Mailer()

    result = mailer.send(
        to="recipient@example.com",
        subject="Test Email from BOB Mailer",
        html="<div><b>Test email sent successfully from BOB Mailer!</b></div>",
        from_name="Divyanshu (BOB Mailer)"
    )

    print(f"Status: {result['status_code']}")
    print(f"Success: {result['success']}")
    if result.get('response'):
        print(f"Response: {result['response']}")
