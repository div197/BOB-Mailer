"""
BOB Mailer - RFC 8058 One-Click Unsubscribe
Break Ordinary Boundaries

Stateless HMAC-SHA256 signed tokens for zero-friction, Gmail/Yahoo-compliant
one-click unsubscribe (RFC 8058) without storing extra token tables.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import quote

from .config import settings
from .sanitize import sanitize_email


def _signing_secret(secret: str | None = None) -> bytes:
    raw = (secret or settings.webhook_secret or settings.api_auth_token or "").strip()
    if not raw or raw in {"your_webhook_secret_here", "replace-with-a-long-random-token"}:
        raise ValueError(
            "A configured WEBHOOK_SECRET or API_AUTH_TOKEN is required for unsubscribe tokens"
        )
    return raw.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * ((4 - len(value) % 4) % 4)
    return base64.urlsafe_b64decode(value + padding)


def generate_unsubscribe_token(
    email: str,
    campaign_id: str | None = None,
    *,
    secret: str | None = None,
    issued_at: int | None = None,
) -> str:
    """Create a URL-safe, HMAC-SHA256 signed unsubscribe token."""
    cleaned = sanitize_email(email)
    if not cleaned.valid:
        raise ValueError(f"Invalid unsubscribe email: {', '.join(cleaned.errors)}")

    payload: dict[str, Any] = {
        "e": cleaned.value,
        "iat": int(time.time()) if issued_at is None else int(issued_at),
    }
    if campaign_id:
        payload["c"] = str(campaign_id).strip()

    encoded_payload = _b64url_encode(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signature = hmac.new(
        _signing_secret(secret),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{encoded_payload}.{_b64url_encode(signature)}"


def verify_unsubscribe_token(
    token: str,
    *,
    secret: str | None = None,
    max_age_seconds: int | None = None,
) -> dict[str, Any] | None:
    """Verify an HMAC-signed unsubscribe token and return its claims or None."""
    if not token or "." not in token:
        return None
    encoded_payload, _, encoded_sig = token.strip().partition(".")
    if not encoded_payload or not encoded_sig:
        return None

    try:
        key = _signing_secret(secret)
        expected_sig = hmac.new(
            key,
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(encoded_sig)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None

        claims = json.loads(_b64url_decode(encoded_payload).decode("utf-8"))
        email_res = sanitize_email(claims.get("e", ""))
        if not email_res.valid:
            return None

        ttl = (
            settings.unsubscribe_token_ttl_seconds
            if max_age_seconds is None
            else max_age_seconds
        )
        iat = int(claims.get("iat", 0))
        if ttl > 0 and (iat <= 0 or (int(time.time()) - iat) > ttl):
            return None

        return {
            "email": email_res.value,
            "campaign_id": claims.get("c"),
            "issued_at": iat,
        }
    except Exception:
        return None


def build_rfc8058_headers(
    base_url: str,
    email: str,
    campaign_id: str | None = None,
    *,
    mailto: str | None = None,
    secret: str | None = None,
) -> dict[str, str]:
    """Build RFC 8058 compliant List-Unsubscribe + List-Unsubscribe-Post headers."""
    clean_base = base_url.strip().rstrip("/")
    if not clean_base.startswith("https://"):
        raise ValueError("RFC 8058 List-Unsubscribe URL must use https://")
    token = generate_unsubscribe_token(email, campaign_id=campaign_id, secret=secret)
    https_target = f"<{clean_base}/api/unsubscribe/{quote(token, safe='')}>"
    targets = [https_target]
    if mailto:
        mailto_res = sanitize_email(mailto)
        if mailto_res.valid:
            targets.append(f"<mailto:{mailto_res.value}?subject=unsubscribe>")
    return {
        "List-Unsubscribe": ", ".join(targets),
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


__all__ = [
    "generate_unsubscribe_token",
    "verify_unsubscribe_token",
    "build_rfc8058_headers",
]
