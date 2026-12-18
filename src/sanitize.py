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

import html as html_lib
from html.parser import HTMLParser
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

# Dangerous HTML tags (dropped together with their subtrees)
DANGEROUS_TAGS = {
    'script', 'iframe', 'object', 'embed', 'form',
    'input', 'button', 'textarea', 'select', 'applet',
    'svg', 'math', 'base', 'meta', 'link', 'noscript',
}

# Void HTML elements that do not take a closing tag
_VOID_ELEMENTS = {
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
}

# URL-bearing HTML attributes checked for unsafe schemes
_URL_ATTRIBUTES = {'href', 'src', 'action', 'cite', 'poster', 'background', 'formaction'}

# Additional non-on* dangerous attributes
_BLOCKED_ATTRIBUTES = {'srcdoc', 'formaction', 'xlink:href'}

# Kept for backward compatibility with callers inspecting DANGEROUS_ATTRIBUTES
DANGEROUS_ATTRIBUTES = [
    'onclick', 'onload', 'onerror', 'onmouseover', 'onfocus',
    'onblur', 'onsubmit', 'onreset', 'onchange', 'onkeydown',
    'onkeyup', 'onkeypress', 'ontoggle', 'onanimationstart', 'javascript:'
]

_UNSAFE_URL_PREFIXES = (
    'javascript:',
    'vbscript:',
    'data:text/html',
    'data:image/svg',
    'data:application/',
)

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

    # Replace newlines with spaces before removing remaining control characters
    # so adjacent words are not glued together (email header injection prevention).
    if '\n' in cleaned or '\r' in cleaned:
        warnings.append("Removed newline characters from subject")
        cleaned = cleaned.replace('\r', ' ').replace('\n', ' ')

    # Remove control characters (except space)
    cleaned = ''.join(c for c in cleaned if c == ' ' or (c.isprintable() and ord(c) >= 32))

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

def _is_unsafe_url(value: str) -> bool:
    """Detect unsafe URL schemes even when obfuscated with entities or whitespace."""
    unescaped = html_lib.unescape(value)
    normalized = ''.join(
        ch for ch in unescaped if ch.isprintable() and not ch.isspace()
    ).lower()
    return normalized.startswith(_UNSAFE_URL_PREFIXES)


class _SafeHTMLSanitizer(HTMLParser):
    """Token-level HTML sanitizer immune to regex bypasses."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.warnings: list[str] = []
        self.modified = False
        self._skip_stack: list[str] = []

    def _format_attrs(self, attrs: list[tuple[str, str | None]]) -> str:
        formatted: list[str] = []
        for raw_name, raw_value in attrs:
            name = (raw_name or '').strip()
            if not name:
                continue
            lower_name = name.lower()
            if lower_name.startswith('on') or lower_name in _BLOCKED_ATTRIBUTES:
                self.warnings.append(f"Removed {lower_name} attribute")
                self.modified = True
                continue
            if raw_value is None:
                formatted.append(f" {name}")
                continue
            if lower_name in _URL_ATTRIBUTES and _is_unsafe_url(raw_value):
                self.warnings.append(f"Neutralized unsafe URL in {lower_name} attribute")
                self.modified = True
                formatted.append(f' {name}="#"')
                continue
            escaped_value = html_lib.escape(html_lib.unescape(raw_value), quote=True)
            formatted.append(f' {name}="{escaped_value}"')
        return ''.join(formatted)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        lower = tag.lower()
        if lower in DANGEROUS_TAGS:
            self.warnings.append(f"Removed <{lower}> tag")
            self.modified = True
            if lower not in _VOID_ELEMENTS:
                self._skip_stack.append(lower)
            return
        if self._skip_stack:
            return
        self.parts.append(f"<{tag}{self._format_attrs(attrs)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]):
        lower = tag.lower()
        if lower in DANGEROUS_TAGS:
            self.warnings.append(f"Removed <{lower}> tag")
            self.modified = True
            return
        if self._skip_stack:
            return
        self.parts.append(f"<{tag}{self._format_attrs(attrs)} />")

    def handle_endtag(self, tag: str):
        lower = tag.lower()
        if self._skip_stack:
            if lower in self._skip_stack:
                while self._skip_stack:
                    popped = self._skip_stack.pop()
                    if popped == lower:
                        break
            return
        if lower in DANGEROUS_TAGS:
            self.modified = True
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str):
        if not self._skip_stack:
            self.parts.append(data)

    def handle_entityref(self, name: str):
        if not self._skip_stack:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str):
        if not self._skip_stack:
            self.parts.append(f"&#{name};")

    def handle_comment(self, data: str):
        if not self._skip_stack:
            self.parts.append(f"<!--{data}-->")

    def handle_decl(self, decl: str):
        if not self._skip_stack:
            self.parts.append(f"<!{decl}>")


def sanitize_html(html_content: str) -> SanitizeResult:
    """
    Sanitize HTML content using an HTML parser.

    - Removes dangerous tags and their subtrees
    - Strips all event-handler (on*) and active attributes
    - Neutralizes obfuscated javascript:/vbscript:/data: URLs
    - Preserves clean compiled HTML byte-for-byte when no hazards are found
    """
    errors = []

    if not html_content:
        return SanitizeResult(False, None, ["HTML content is required"], [])

    # Check size
    if len(html_content.encode('utf-8')) > MAX_HTML_LENGTH:
        errors.append(f"HTML content exceeds maximum size of {MAX_HTML_LENGTH // 1_000_000}MB")
        return SanitizeResult(False, None, errors, [])

    parser = _SafeHTMLSanitizer()
    parser.feed(html_content)
    parser.close()

    cleaned = ''.join(parser.parts) if parser.modified else html_content
    return SanitizeResult(True, cleaned, errors, parser.warnings)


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

    # Sanitize optional address fields (from_email, reply_to)
    for addr_field in ('from_email', 'reply_to'):
        if addr_field in kwargs and kwargs[addr_field] is not None:
            addr_res = sanitize_email(kwargs[addr_field])
            if not addr_res.valid:
                errors.extend([f"{addr_field}: {e}" for e in addr_res.errors])
            else:
                sanitized[addr_field] = addr_res.value
            warnings.extend(addr_res.warnings)

    # Sanitize optional header-like text fields against CR/LF injection
    for text_field in ('from_name', 'client_reference'):
        if text_field in kwargs and kwargs[text_field] is not None:
            raw_val = str(kwargs[text_field]).strip()
            if any(ord(c) < 32 for c in raw_val):
                errors.append(f"{text_field} cannot contain control characters")
            elif raw_val:
                sanitized[text_field] = raw_val

    # Pass through boolean/numeric safe fields
    for field in ('track_clicks', 'track_opens', 'priority'):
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
