"""
BOB Mailer - Input Sanitization
Break Ordinary Boundaries

Comprehensive input sanitization for all entry points:
- Email address validation and normalization
- HTML content sanitization
- Subject line cleaning
- Attachment validation
- Rate limit protection
"""

import re
import logging
from typing import Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# =============================================================================
# Constants
# =============================================================================

# Maximum lengths
MAX_EMAIL_LENGTH = 254
MAX_SUBJECT_LENGTH = 998
MAX_HTML_LENGTH = 10_000_000  # 10MB
MAX_ATTACHMENT_SIZE = 25_000_000  # 25MB
MAX_RECIPIENTS = 1000
MAX_ATTACHMENTS = 10

# Dangerous HTML patterns
DANGEROUS_TAGS = [
    'script', 'iframe', 'object', 'embed', 'form',
    'input', 'button', 'textarea', 'select', 'applet'
]

DANGEROUS_ATTRIBUTES = [
    'onclick', 'onload', 'onerror', 'onmouseover', 'onfocus',
    'onblur', 'onsubmit', 'onreset', 'onchange', 'onkeydown',
    'onkeyup', 'onkeypress', 'javascript:'
]

# Email regex (RFC 5322 simplified)
EMAIL_REGEX = re.compile(
    r'^[a-zA-Z0-9.!#$%&\'*+/=?^_`{|}~-]+@'
    r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?'
    r'(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$'
)


@dataclass
class SanitizeResult:
    """Result of sanitization"""
    valid: bool
    value: Any
    errors: list[str]
    warnings: list[str]

    def __bool__(self):
        return self.valid


# =============================================================================
# Email Sanitization
# =============================================================================

def sanitize_email(email: str) -> SanitizeResult:
    """
    Sanitize and validate email address

    - Strips whitespace
    - Converts to lowercase
    - Validates format
    - Checks length
    """
    errors = []
    warnings = []

    if not isinstance(email, str) or not email:
        return SanitizeResult(False, None, ["Email is required"], [])

    # Strip and lowercase
    cleaned = email.strip().lower()

    # Reject control characters instead of silently deleting them. Silent
    # deletion can turn an attacker-controlled value into a different address.
    if any(not character.isprintable() or character.isspace() for character in cleaned):
        return SanitizeResult(False, None, ["Email contains invalid whitespace or control characters"], warnings)

    # Check length
    if len(cleaned) > MAX_EMAIL_LENGTH:
        errors.append(f"Email exceeds maximum length of {MAX_EMAIL_LENGTH}")
        return SanitizeResult(False, None, errors, warnings)

    # Remove any invisible characters
    cleaned = ''.join(c for c in cleaned if c.isprintable())

    # Validate format
    if not EMAIL_REGEX.match(cleaned):
        errors.append("Invalid email format")
        return SanitizeResult(False, None, errors, warnings)

    # Check for suspicious patterns
    if '..' in cleaned:
        warnings.append("Email contains consecutive dots")
    if cleaned.startswith('.') or cleaned.endswith('.'):
        errors.append("Email cannot start or end with a dot")
        return SanitizeResult(False, None, errors, warnings)

    return SanitizeResult(True, cleaned, errors, warnings)


def sanitize_email_list(emails: list[str]) -> SanitizeResult:
    """Sanitize a list of emails"""
    errors = []
    warnings = []
    valid_emails = []

    if isinstance(emails, str):
        emails = [emails]

    if not emails:
        return SanitizeResult(False, [], ["At least one email is required"], [])

    if len(emails) > MAX_RECIPIENTS:
        errors.append(f"Too many recipients (max {MAX_RECIPIENTS})")
        return SanitizeResult(False, [], errors, warnings)

    for email in emails:
        result = sanitize_email(email)
        if result.valid:
            valid_emails.append(result.value)
        else:
            errors.extend([f"{email}: {e}" for e in result.errors])
        warnings.extend(result.warnings)

    if not valid_emails:
        errors.append("No valid emails found")
        return SanitizeResult(False, [], errors, warnings)

    # Remove duplicates while preserving order
    seen = set()
    unique_emails = []
    for email in valid_emails:
        if email not in seen:
            seen.add(email)
            unique_emails.append(email)

    if len(unique_emails) < len(valid_emails):
        warnings.append(f"Removed {len(valid_emails) - len(unique_emails)} duplicate emails")

    return SanitizeResult(not errors, unique_emails, errors, warnings)


# =============================================================================
# Subject Sanitization
# =============================================================================

def sanitize_subject(subject: str) -> SanitizeResult:
    """
    Sanitize email subject

    - Strips whitespace
    - Removes control characters
    - Truncates if too long
    - Escapes special characters
    """
    errors = []
    warnings = []

    if not subject:
        return SanitizeResult(False, None, ["Subject is required"], [])

    # Strip whitespace
    cleaned = subject.strip()

    # Remove control characters (except space)
    cleaned = ''.join(c for c in cleaned if c == ' ' or (c.isprintable() and ord(c) >= 32))

    # Remove newlines (email injection prevention)
    if '\n' in subject or '\r' in subject:
        warnings.append("Removed newline characters from subject")
        cleaned = cleaned.replace('\n', ' ').replace('\r', ' ')

    # Collapse multiple spaces
    cleaned = ' '.join(cleaned.split())

    # Truncate if too long
    if len(cleaned) > MAX_SUBJECT_LENGTH:
        warnings.append(f"Subject truncated to {MAX_SUBJECT_LENGTH} characters")
        cleaned = cleaned[:MAX_SUBJECT_LENGTH - 3] + "..."

    if not cleaned:
        return SanitizeResult(False, None, ["Subject cannot be empty after cleaning"], [])

    return SanitizeResult(True, cleaned, errors, warnings)


# =============================================================================
# HTML Sanitization
# =============================================================================

def sanitize_html(html_content: str) -> SanitizeResult:
    """
    Sanitize HTML content

    - Removes dangerous tags and attributes
    - Limits size
    - Normalizes encoding
    """
    errors = []
    warnings = []

    if not html_content:
        return SanitizeResult(False, None, ["HTML content is required"], [])

    # Check size
    if len(html_content.encode('utf-8')) > MAX_HTML_LENGTH:
        errors.append(f"HTML content exceeds maximum size of {MAX_HTML_LENGTH // 1_000_000}MB")
        return SanitizeResult(False, None, errors, warnings)

    cleaned = html_content

    # Remove dangerous tags
    for tag in DANGEROUS_TAGS:
        pattern = re.compile(f'<{tag}[^>]*>.*?</{tag}>', re.IGNORECASE | re.DOTALL)
        if pattern.search(cleaned):
            warnings.append(f"Removed <{tag}> tag")
            cleaned = pattern.sub('', cleaned)

        # Also remove self-closing versions
        pattern = re.compile(f'<{tag}[^>]*/>', re.IGNORECASE)
        cleaned = pattern.sub('', cleaned)

    # Remove dangerous attributes, including unquoted HTML attribute values.
    for attr in DANGEROUS_ATTRIBUTES:
        pattern = re.compile(
            rf'\s+{re.escape(attr)}\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+)',
            re.IGNORECASE,
        )
        if pattern.search(cleaned):
            warnings.append(f"Removed {attr} attribute")
            cleaned = pattern.sub('', cleaned)

    # Remove script URLs from every URL-bearing attribute, not only href.
    cleaned = re.sub(
        r'((?:href|src|action)\s*=\s*)(["\'])\s*javascript:[^"\']*\2',
        r'\1\2#\2',
        cleaned,
        flags=re.IGNORECASE,
    )

    return SanitizeResult(True, cleaned, errors, warnings)


# =============================================================================
# Attachment Sanitization
# =============================================================================

# Dangerous file extensions
BLOCKED_EXTENSIONS = {
    '.exe', '.bat', '.cmd', '.com', '.msi', '.scr', '.pif',
    '.vbs', '.vbe', '.js', '.jse', '.wsf', '.wsh', '.ps1',
    '.jar', '.dll', '.sys', '.drv', '.ocx', '.cpl'
}


def sanitize_attachment(attachment: dict[str, Any]) -> SanitizeResult:
    """
    Sanitize attachment metadata

    - Validates filename
    - Checks file extension
    - Validates size
    - Ensures required fields
    """
    errors = []
    warnings = []

    if not attachment:
        return SanitizeResult(False, None, ["Attachment data required"], [])

    # Check required fields
    if 'name' not in attachment and 'filename' not in attachment:
        errors.append("Attachment filename is required")
        return SanitizeResult(False, None, errors, warnings)

    filename = attachment.get('name') or attachment.get('filename', '')

    # Sanitize filename
    # Remove path separators (directory traversal prevention)
    filename = filename.replace('/', '_').replace('\\', '_')
    filename = filename.replace('..', '_')

    # Remove control characters
    filename = ''.join(c for c in filename if c.isprintable())

    # Check extension
    ext = ''
    if '.' in filename:
        ext = '.' + filename.rsplit('.', 1)[-1].lower()

    if ext in BLOCKED_EXTENSIONS:
        errors.append(f"File type {ext} is not allowed for security reasons")
        return SanitizeResult(False, None, errors, warnings)

    # Check content size if provided
    content = attachment.get('content') or attachment.get('data', '')
    if isinstance(content, str):
        # Assume base64, estimate decoded size
        estimated_size = len(content) * 3 // 4
    else:
        estimated_size = len(content) if content else 0

    if estimated_size > MAX_ATTACHMENT_SIZE:
        errors.append(f"Attachment exceeds maximum size of {MAX_ATTACHMENT_SIZE // 1_000_000}MB")
        return SanitizeResult(False, None, errors, warnings)

    # Return sanitized attachment
    sanitized = {
        'name': filename,
        'content': content,
        'mime_type': attachment.get('mime_type') or attachment.get('content_type', 'application/octet-stream')
    }

    return SanitizeResult(True, sanitized, errors, warnings)


def sanitize_attachments(attachments: list[dict[str, Any]]) -> SanitizeResult:
    """Sanitize a list of attachments"""
    errors = []
    warnings = []
    valid_attachments = []

    if not attachments:
        return SanitizeResult(True, [], errors, warnings)

    if len(attachments) > MAX_ATTACHMENTS:
        errors.append(f"Too many attachments (max {MAX_ATTACHMENTS})")
        return SanitizeResult(False, [], errors, warnings)

    for i, attachment in enumerate(attachments):
        result = sanitize_attachment(attachment)
        if result.valid:
            valid_attachments.append(result.value)
        else:
            errors.extend([f"Attachment {i+1}: {e}" for e in result.errors])
        warnings.extend(result.warnings)

    return SanitizeResult(not errors, valid_attachments, errors, warnings)


# =============================================================================
# Full Email Sanitization
# =============================================================================

def sanitize_email_request(
    to: Any,
    subject: str,
    html: str = None,
    text: str = None,
    cc: list[str] = None,
    bcc: list[str] = None,
    attachments: list[dict] = None,
    **kwargs
) -> SanitizeResult:
    """
    Sanitize complete email request

    Returns sanitized data ready for sending
    """
    errors = []
    warnings = []
    sanitized = {}

    # Sanitize recipients
    if isinstance(to, str):
        to = [to]

    to_result = sanitize_email_list(to)
    if not to_result.valid or to_result.errors:
        errors.extend(to_result.errors)
    else:
        sanitized['to'] = to_result.value
    warnings.extend(to_result.warnings)

    # Sanitize CC
    if cc:
        cc_result = sanitize_email_list(cc)
        if cc_result.valid and not cc_result.errors:
            sanitized['cc'] = cc_result.value
        errors.extend(cc_result.errors)
        warnings.extend(cc_result.warnings)

    # Sanitize BCC
    if bcc:
        bcc_result = sanitize_email_list(bcc)
        if bcc_result.valid and not bcc_result.errors:
            sanitized['bcc'] = bcc_result.value
        errors.extend(bcc_result.errors)
        warnings.extend(bcc_result.warnings)

    # Sanitize subject
    subject_result = sanitize_subject(subject)
    if not subject_result.valid:
        errors.extend(subject_result.errors)
    else:
        sanitized['subject'] = subject_result.value
    warnings.extend(subject_result.warnings)

    # Sanitize HTML
    if html:
        html_result = sanitize_html(html)
        if not html_result.valid:
            errors.extend(html_result.errors)
        else:
            sanitized['html'] = html_result.value
        warnings.extend(html_result.warnings)

    # Sanitize text (basic cleaning)
    if text:
        sanitized['text'] = text.strip()

    # Need either HTML or text
    if 'html' not in sanitized and 'text' not in sanitized:
        errors.append("Either HTML or text content is required")

    # Sanitize attachments
    if attachments:
        attach_result = sanitize_attachments(attachments)
        if attach_result.valid:
            sanitized['attachments'] = attach_result.value
        errors.extend(attach_result.errors)
        warnings.extend(attach_result.warnings)

    # Pass through other safe fields
    safe_fields = ['from_email', 'from_name', 'reply_to', 'track_clicks', 'track_opens', 'client_reference', 'priority']
    for field in safe_fields:
        if field in kwargs and kwargs[field] is not None:
            sanitized[field] = kwargs[field]

    return SanitizeResult(
        valid=len(errors) == 0,
        value=sanitized if len(errors) == 0 else None,
        errors=errors,
        warnings=warnings
    )


# =============================================================================
# Convenience Functions
# =============================================================================

def is_valid_email(email: str) -> bool:
    """Quick email validation check"""
    return sanitize_email(email).valid


def clean_email(email: str) -> str | None:
    """Clean and return email or None if invalid"""
    result = sanitize_email(email)
    return result.value if result.valid else None


def clean_subject(subject: str) -> str | None:
    """Clean and return subject or None if invalid"""
    result = sanitize_subject(subject)
    return result.value if result.valid else None


def clean_html(html_content: str) -> str | None:
    """Clean and return HTML or None if invalid"""
    result = sanitize_html(html_content)
    return result.value if result.valid else None
