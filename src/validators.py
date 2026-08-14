"""
BOB Mailer - Validators
Break Ordinary Boundaries

Email and input validation with RFC compliance
"""

import re
from typing import Any
from dataclasses import dataclass
import logging

from .exceptions import (
    InvalidEmailError,
    EmptyRecipientsError,
    InvalidSubjectError,
    InvalidContentError,
    AttachmentError,
    ValidationError
)

logger = logging.getLogger(__name__)


# =============================================================================
# Email Validation (RFC 5321/5322 Compliant)
# =============================================================================

# RFC 5322 compliant email regex (simplified but robust)
EMAIL_REGEX = re.compile(
    r"^(?P<local>[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+)"
    r"@"
    r"(?P<domain>[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*)"
    r"$"
)

# Common disposable email domains to warn about
DISPOSABLE_DOMAINS = {
    "tempmail.com", "throwaway.email", "guerrillamail.com",
    "10minutemail.com", "mailinator.com", "yopmail.com",
    "temp-mail.org", "fakeinbox.com", "trashmail.com"
}

# Common typo corrections for popular domains
DOMAIN_TYPO_CORRECTIONS = {
    "gmial.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmail.co": "gmail.com",
    "gamil.com": "gmail.com",
    "hotmal.com": "hotmail.com",
    "hotmai.com": "hotmail.com",
    "yahooo.com": "yahoo.com",
    "yaho.com": "yahoo.com",
    "outloo.com": "outlook.com",
    "outlok.com": "outlook.com",
}


@dataclass
class EmailValidationResult:
    """Result of email validation"""
    valid: bool
    email: str
    normalized: str
    local_part: str
    domain: str
    warnings: list[str]
    suggestion: str | None = None

    def __bool__(self) -> bool:
        return self.valid


def validate_email(email: str, strict: bool = True) -> EmailValidationResult:
    """
    Validate email address

    Args:
        email: Email address to validate
        strict: If True, raise exception on invalid. If False, return result.

    Returns:
        EmailValidationResult with validation details

    Raises:
        InvalidEmailError: If strict=True and email is invalid
    """
    warnings = []
    suggestion = None

    # Basic cleanup
    email = email.strip().lower()
    original_email = email

    # Check for empty
    if not email:
        if strict:
            raise InvalidEmailError(email, "Email address cannot be empty")
        return EmailValidationResult(
            valid=False, email=original_email, normalized=email,
            local_part="", domain="", warnings=["Empty email address"]
        )

    # Check length
    if len(email) > 254:
        if strict:
            raise InvalidEmailError(email, "Email address too long (max 254 characters)")
        return EmailValidationResult(
            valid=False, email=original_email, normalized=email,
            local_part="", domain="", warnings=["Email too long"]
        )

    # Check regex match
    match = EMAIL_REGEX.match(email)
    if not match:
        if strict:
            raise InvalidEmailError(email, "Invalid email format")
        return EmailValidationResult(
            valid=False, email=original_email, normalized=email,
            local_part="", domain="", warnings=["Invalid format"]
        )

    local_part = match.group("local")
    domain = match.group("domain")

    # Check local part length (max 64)
    if len(local_part) > 64:
        if strict:
            raise InvalidEmailError(email, "Local part too long (max 64 characters)")
        return EmailValidationResult(
            valid=False, email=original_email, normalized=email,
            local_part=local_part, domain=domain, warnings=["Local part too long"]
        )

    # Check for domain typos
    if domain in DOMAIN_TYPO_CORRECTIONS:
        corrected_domain = DOMAIN_TYPO_CORRECTIONS[domain]
        suggestion = f"{local_part}@{corrected_domain}"
        warnings.append(f"Did you mean {suggestion}?")

    # Check for disposable email
    if domain in DISPOSABLE_DOMAINS:
        warnings.append("This appears to be a disposable email address")

    # Check for plus addressing (valid but worth noting)
    if '+' in local_part:
        warnings.append("Email contains plus addressing")

    # Normalize (lowercase, strip)
    normalized = f"{local_part}@{domain}"

    return EmailValidationResult(
        valid=True,
        email=original_email,
        normalized=normalized,
        local_part=local_part,
        domain=domain,
        warnings=warnings,
        suggestion=suggestion
    )


def validate_email_list(
    emails: list[str],
    allow_empty: bool = False,
    max_recipients: int = 50
) -> tuple[list[str], list[dict[str, Any]]]:
    """
    Validate list of email addresses

    Args:
        emails: List of email addresses
        allow_empty: Allow empty list
        max_recipients: Maximum number of recipients

    Returns:
        Tuple of (valid_emails, errors)

    Raises:
        EmptyRecipientsError: If list empty and allow_empty=False
        ValidationError: If too many recipients
    """
    if not emails and not allow_empty:
        raise EmptyRecipientsError()

    if len(emails) > max_recipients:
        raise ValidationError(
            f"Too many recipients. Maximum: {max_recipients}",
            field="to",
            count=len(emails),
            max=max_recipients
        )

    valid_emails = []
    errors = []

    for email in emails:
        result = validate_email(email, strict=False)
        if result.valid:
            valid_emails.append(result.normalized)
            if result.warnings:
                errors.append({
                    "email": email,
                    "type": "warning",
                    "messages": result.warnings
                })
        else:
            errors.append({
                "email": email,
                "type": "error",
                "messages": result.warnings
            })

    return valid_emails, errors


# =============================================================================
# Content Validation
# =============================================================================

def validate_subject(subject: str, max_length: int = 998) -> str:
    """
    Validate and sanitize email subject

    Args:
        subject: Email subject line
        max_length: Maximum length (RFC 5322 recommends 78, allows 998)

    Returns:
        Sanitized subject

    Raises:
        InvalidSubjectError: If subject is invalid
    """
    if not subject or not subject.strip():
        raise InvalidSubjectError("Subject cannot be empty")

    subject = subject.strip()

    # Remove control characters
    subject = ''.join(char for char in subject if ord(char) >= 32 or char in '\t')

    # Remove newlines (prevent header injection)
    subject = subject.replace('\r', '').replace('\n', ' ')

    if len(subject) > max_length:
        raise InvalidSubjectError(f"Subject too long (max {max_length} characters)")

    return subject


def validate_html_content(html_content: str, max_size: int = 10 * 1024 * 1024) -> str:
    """
    Validate HTML email content

    Args:
        html_content: HTML content
        max_size: Maximum size in bytes (default 10MB)

    Returns:
        Validated HTML content

    Raises:
        InvalidContentError: If content is invalid
    """
    if not html_content or not html_content.strip():
        raise InvalidContentError("Email body cannot be empty")

    if len(html_content.encode('utf-8')) > max_size:
        raise InvalidContentError(f"Email content too large (max {max_size // (1024*1024)}MB)")

    # Basic security: Check for potentially dangerous patterns
    dangerous_patterns = [
        r'<script[^>]*>',  # Script tags
        r'javascript:',     # JavaScript URLs
        r'on\w+\s*=',       # Event handlers
    ]

    for pattern in dangerous_patterns:
        if re.search(pattern, html_content, re.IGNORECASE):
            logger.warning(f"Potentially dangerous content pattern detected: {pattern}")

    return html_content


def sanitize_html(html_content: str) -> str:
    """
    Sanitize HTML content for email

    Removes potentially dangerous elements while preserving safe formatting.

    Args:
        html_content: Raw HTML

    Returns:
        Sanitized HTML
    """
    # Remove script tags and content
    html_content = re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)

    # Remove style tags (optional, can be removed)
    # html_content = re.sub(r'<style[^>]*>.*?</style>', '', html_content, flags=re.DOTALL | re.IGNORECASE)

    # Remove event handlers
    html_content = re.sub(r'\s+on\w+\s*=\s*["\'][^"\']*["\']', '', html_content, flags=re.IGNORECASE)

    # Remove javascript: URLs
    html_content = re.sub(r'href\s*=\s*["\']javascript:[^"\']*["\']', 'href="#"', html_content, flags=re.IGNORECASE)

    return html_content


# =============================================================================
# Attachment Validation
# =============================================================================

# Dangerous file extensions
DANGEROUS_EXTENSIONS = {
    '.exe', '.bat', '.cmd', '.com', '.pif', '.scr', '.vbs', '.vbe',
    '.js', '.jse', '.ws', '.wsf', '.wsc', '.wsh', '.ps1', '.ps1xml',
    '.ps2', '.ps2xml', '.psc1', '.psc2', '.msc', '.msi', '.msp', '.mst'
}

# Maximum attachment size (25MB - ZeptoMail limit)
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024


def validate_attachment(
    filename: str,
    content: bytes = None,
    content_type: str = None
) -> dict[str, Any]:
    """
    Validate email attachment

    Args:
        filename: Attachment filename
        content: File content (bytes)
        content_type: MIME type

    Returns:
        Validated attachment dict

    Raises:
        AttachmentError: If attachment is invalid
    """
    if not filename:
        raise AttachmentError("Attachment filename is required")

    # Check for dangerous extensions
    ext = '.' + filename.split('.')[-1].lower() if '.' in filename else ''
    if ext in DANGEROUS_EXTENSIONS:
        raise AttachmentError(
            f"File type '{ext}' is not allowed for security reasons",
            filename=filename
        )

    # Check size
    if content and len(content) > MAX_ATTACHMENT_SIZE:
        raise AttachmentError(
            f"Attachment too large. Maximum size: {MAX_ATTACHMENT_SIZE // (1024*1024)}MB",
            filename=filename
        )

    # Sanitize filename
    safe_filename = re.sub(r'[^\w\-_\. ]', '_', filename)

    return {
        "filename": safe_filename,
        "content_type": content_type or "application/octet-stream",
        "size": len(content) if content else 0
    }


# =============================================================================
# Full Email Validation
# =============================================================================

@dataclass
class EmailValidation:
    """Complete email validation result"""
    valid: bool
    errors: list[str]
    warnings: list[str]
    sanitized: dict[str, Any]


def validate_email_payload(
    to: list[str] | str,
    subject: str,
    html: str,
    cc: list[str] = None,
    bcc: list[str] = None,
    attachments: list[dict] = None,
    strict: bool = True
) -> EmailValidation:
    """
    Validate complete email payload

    Args:
        to: Recipient(s)
        subject: Subject line
        html: HTML content
        cc: CC recipients
        bcc: BCC recipients
        attachments: Attachment list
        strict: Raise on errors

    Returns:
        EmailValidation result

    Raises:
        ValidationError: If strict and validation fails
    """
    errors = []
    warnings = []
    sanitized = {}

    # Normalize to list
    if isinstance(to, str):
        to = [to]

    # Validate recipients
    try:
        valid_to, to_errors = validate_email_list(to)
        sanitized['to'] = valid_to
        for err in to_errors:
            if err['type'] == 'error':
                errors.append(f"Invalid recipient: {err['email']}")
            else:
                warnings.extend(err['messages'])
    except (EmptyRecipientsError, ValidationError) as e:
        errors.append(str(e))
        sanitized['to'] = []

    # Validate CC
    if cc:
        try:
            valid_cc, cc_errors = validate_email_list(cc, allow_empty=True)
            sanitized['cc'] = valid_cc
            for err in cc_errors:
                if err['type'] == 'error':
                    warnings.append(f"Invalid CC: {err['email']}")
        except ValidationError as e:
            warnings.append(str(e))
            sanitized['cc'] = []

    # Validate BCC
    if bcc:
        try:
            valid_bcc, bcc_errors = validate_email_list(bcc, allow_empty=True)
            sanitized['bcc'] = valid_bcc
            for err in bcc_errors:
                if err['type'] == 'error':
                    warnings.append(f"Invalid BCC: {err['email']}")
        except ValidationError as e:
            warnings.append(str(e))
            sanitized['bcc'] = []

    # Validate subject
    try:
        sanitized['subject'] = validate_subject(subject)
    except InvalidSubjectError as e:
        errors.append(str(e))
        sanitized['subject'] = subject or ""

    # Validate HTML content
    try:
        validated_html = validate_html_content(html)
        sanitized['html'] = sanitize_html(validated_html)
    except InvalidContentError as e:
        errors.append(str(e))
        sanitized['html'] = html or ""

    # Validate attachments
    if attachments:
        sanitized['attachments'] = []
        for att in attachments:
            try:
                validated = validate_attachment(
                    att.get('filename', ''),
                    att.get('content'),
                    att.get('content_type')
                )
                sanitized_attachment = dict(att)
                sanitized_attachment['filename'] = validated['filename']
                sanitized_attachment['content_type'] = validated['content_type']
                sanitized['attachments'].append(sanitized_attachment)
            except AttachmentError as e:
                warnings.append(str(e))

    valid = len(errors) == 0

    if not valid and strict:
        raise ValidationError(
            message="; ".join(errors),
            field="email_payload",
            errors=errors,
            warnings=warnings
        )

    return EmailValidation(
        valid=valid,
        errors=errors,
        warnings=warnings,
        sanitized=sanitized
    )
