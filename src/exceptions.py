"""
BOB Mailer - Exceptions
Break Ordinary Boundaries

Custom exception hierarchy for precise error handling
"""

from typing import Any


class BOBMailerError(Exception):
    """
    Base exception for all BOB Mailer errors

    All custom exceptions inherit from this class,
    allowing catch-all handling when needed.
    """

    def __init__(
        self,
        message: str,
        code: str = "BOB_ERROR",
        details: dict[str, Any] | None = None
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for API responses"""
        return {
            "error": True,
            "code": self.code,
            "message": self.message,
            "details": self.details
        }

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


# =============================================================================
# Configuration Errors
# =============================================================================

class ConfigurationError(BOBMailerError):
    """Configuration-related errors"""

    def __init__(self, message: str, field: str = None, **kwargs):
        super().__init__(
            message=message,
            code="CONFIG_ERROR",
            details={"field": field, **kwargs}
        )


class MissingAPIKeyError(ConfigurationError):
    """API key not configured"""

    def __init__(self):
        super().__init__(
            message="ZeptoMail API key not configured. Set ZEPTOMAIL_API_KEY environment variable.",
            field="ZEPTOMAIL_API_KEY"
        )


class InvalidConfigurationError(ConfigurationError):
    """Invalid configuration value"""

    def __init__(self, field: str, value: Any, expected: str):
        super().__init__(
            message=f"Invalid value for {field}: {value}. Expected: {expected}",
            field=field,
            value=str(value),
            expected=expected
        )


# =============================================================================
# Validation Errors
# =============================================================================

class ValidationError(BOBMailerError):
    """Input validation errors"""

    def __init__(self, message: str, field: str = None, **kwargs):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details={"field": field, **kwargs}
        )


class InvalidEmailError(ValidationError):
    """Invalid email address format"""

    def __init__(self, email: str, reason: str = "Invalid format"):
        super().__init__(
            message=f"Invalid email address: {email}. {reason}",
            field="email",
            email=email,
            reason=reason
        )


class EmptyRecipientsError(ValidationError):
    """No recipients specified"""

    def __init__(self):
        super().__init__(
            message="At least one recipient email address is required",
            field="to"
        )


class InvalidSubjectError(ValidationError):
    """Invalid or empty subject"""

    def __init__(self, reason: str = "Subject cannot be empty"):
        super().__init__(
            message=f"Invalid email subject: {reason}",
            field="subject",
            reason=reason
        )


class InvalidContentError(ValidationError):
    """Invalid email content"""

    def __init__(self, reason: str = "Email body cannot be empty"):
        super().__init__(
            message=f"Invalid email content: {reason}",
            field="html",
            reason=reason
        )


class AttachmentError(ValidationError):
    """Attachment-related errors"""

    def __init__(self, message: str, filename: str = None):
        super().__init__(
            message=message,
            field="attachments",
            filename=filename
        )


class IdempotencyConflictError(BOBMailerError):
    """Same Idempotency-Key reused with a different request payload."""

    def __init__(self, key: str):
        super().__init__(
            message="Idempotency-Key was already used with a different request payload",
            code="IDEMPOTENCY_CONFLICT",
            details={"idempotency_key": key},
        )


# =============================================================================
# API Errors
# =============================================================================

class APIError(BOBMailerError):
    """ZeptoMail API errors"""

    def __init__(
        self,
        message: str,
        status_code: int = 0,
        response: dict = None,
        **kwargs
    ):
        super().__init__(
            message=message,
            code="API_ERROR",
            details={
                "status_code": status_code,
                "response": response,
                **kwargs
            }
        )
        self.status_code = status_code
        self.response = response


class AuthenticationError(APIError):
    """API authentication failed (401)"""

    def __init__(self, message: str = "Invalid API key or authentication failed"):
        super().__init__(
            message=message,
            status_code=401
        )


class AuthorizationError(APIError):
    """API authorization failed (403)"""

    def __init__(self, message: str = "Not authorized to perform this action"):
        super().__init__(
            message=message,
            status_code=403
        )


class RateLimitError(APIError):
    """API rate limit exceeded (429)"""

    def __init__(self, retry_after: int = None):
        message = "API rate limit exceeded"
        if retry_after:
            message += f". Retry after {retry_after} seconds"

        super().__init__(
            message=message,
            status_code=429,
            retry_after=retry_after
        )
        self.retry_after = retry_after


class ServerError(APIError):
    """API server error (5xx)"""

    def __init__(self, status_code: int = 500, message: str = "ZeptoMail server error"):
        super().__init__(
            message=message,
            status_code=status_code
        )


class NetworkError(APIError):
    """Network connectivity errors"""

    def __init__(self, message: str = "Network error occurred", original_error: str = None):
        super().__init__(
            message=message,
            status_code=0,
            original_error=original_error
        )


class TimeoutError(NetworkError):
    """Request timeout"""

    def __init__(self, timeout: float = None):
        message = "Request timed out"
        if timeout:
            message += f" after {timeout} seconds"

        super().__init__(message=message)
        self.timeout = timeout


# =============================================================================
# Queue Errors
# =============================================================================

class QueueError(BOBMailerError):
    """Queue-related errors"""

    def __init__(self, message: str, **kwargs):
        super().__init__(
            message=message,
            code="QUEUE_ERROR",
            details=kwargs
        )


class QueueFullError(QueueError):
    """Queue has reached maximum capacity"""

    def __init__(self, max_size: int):
        super().__init__(
            message=f"Queue is full. Maximum size: {max_size}",
            max_size=max_size
        )


class JobNotFoundError(QueueError):
    """Job not found in queue"""

    def __init__(self, job_id: str):
        super().__init__(
            message=f"Job not found: {job_id}",
            job_id=job_id
        )


class JobAlreadyProcessedError(QueueError):
    """Job has already been processed"""

    def __init__(self, job_id: str, status: str):
        super().__init__(
            message=f"Job {job_id} has already been processed (status: {status})",
            job_id=job_id,
            status=status
        )


# =============================================================================
# Template Errors
# =============================================================================

class TemplateError(BOBMailerError):
    """Template-related errors"""

    def __init__(self, message: str, template_name: str = None, **kwargs):
        super().__init__(
            message=message,
            code="TEMPLATE_ERROR",
            details={"template": template_name, **kwargs}
        )


class TemplateNotFoundError(TemplateError):
    """Template file not found"""

    def __init__(self, template_name: str):
        super().__init__(
            message=f"Template not found: {template_name}",
            template_name=template_name
        )


class TemplateRenderError(TemplateError):
    """Template rendering failed"""

    def __init__(self, template_name: str, error: str):
        super().__init__(
            message=f"Failed to render template '{template_name}': {error}",
            template_name=template_name,
            render_error=error
        )


# =============================================================================
# Database Errors
# =============================================================================

class DatabaseError(BOBMailerError):
    """Database-related errors"""

    def __init__(self, message: str, **kwargs):
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            details=kwargs
        )


class ConnectionError(DatabaseError):
    """Database connection failed"""

    def __init__(self, db_path: str, error: str):
        super().__init__(
            message=f"Failed to connect to database: {error}",
            db_path=db_path,
            original_error=error
        )


# =============================================================================
# Worker Errors
# =============================================================================

class WorkerError(BOBMailerError):
    """Worker-related errors"""

    def __init__(self, message: str, **kwargs):
        super().__init__(
            message=message,
            code="WORKER_ERROR",
            details=kwargs
        )


class WorkerAlreadyRunningError(WorkerError):
    """Worker is already running"""

    def __init__(self):
        super().__init__(message="Worker is already running")


class WorkerNotRunningError(WorkerError):
    """Worker is not running"""

    def __init__(self):
        super().__init__(message="Worker is not running")


# =============================================================================
# Utility Functions
# =============================================================================

def raise_for_status(status_code: int, response: dict = None):
    """
    Raise appropriate exception based on HTTP status code

    Args:
        status_code: HTTP status code
        response: API response dict

    Raises:
        Appropriate APIError subclass
    """
    if 200 <= status_code < 300:
        return  # Success

    message = "Unknown error"
    if response:
        error = response.get("error", {})
        if isinstance(error, dict):
            message = error.get("message", message)
        else:
            message = str(error)

    if status_code == 401:
        raise AuthenticationError(message)
    elif status_code == 403:
        raise AuthorizationError(message)
    elif status_code == 429:
        retry_after = response.get("retry_after") if response else None
        raise RateLimitError(retry_after=retry_after)
    elif status_code >= 500:
        raise ServerError(status_code=status_code, message=message)
    else:
        raise APIError(message=message, status_code=status_code, response=response)
