"""
BOB Mailer - Break Ordinary Boundaries
Enterprise Email System v2.3.0 Beta (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)

Features:
- Queue-based email processing with SQLite backend
- Automatic retries with exponential backoff
- Rate limiting and batch sending
- Template support with Markdown/HTML (auto-creates defaults)
- Worker daemon for background processing
- Campaign management with A/B testing (fully integrated)
- Analytics and metrics tracking
- Health monitoring and Prometheus metrics
- REST API server (CLI command available)
- Webhook handlers for delivery events (campaign integration)
- Beautiful CLI interface with all commands

v2.2.0 Autonomous Features:
- Autonomous scheduler for scheduled campaigns and cleanup
- Self-healing worker with stale job recovery
- Automatic bounce/complaint suppression
- Campaign auto-completion detection
- Comprehensive audit logging
- Input sanitization at all entry points

v2.3.0 Beta Features:
- Fixed scheduler datetime parsing bugs
- Fixed health monitor database/rate_limiter checks
- Integrated bounce suppression with worker sending
- Full campaign CLI (list, create, show, start, pause, resume, delete, add-recipient, add-variant)
"""

__version__ = "2.3.0"
__author__ = "Divyanshu Singh Chouhan"
__license__ = "MIT"
__codename__ = "Beta"

# =============================================================================
# Configuration
# =============================================================================
from .config import Settings, settings, get_settings

# =============================================================================
# Exceptions
# =============================================================================
from .exceptions import (
    BOBMailerError,
    ConfigurationError,
    MissingAPIKeyError,
    InvalidConfigurationError,
    ValidationError,
    InvalidEmailError,
    InvalidContentError,
    APIError,
    RateLimitError,
    AuthenticationError,
    ServerError,
    NetworkError,
    QueueError,
    QueueFullError,
    JobNotFoundError,
    TemplateError,
    TemplateNotFoundError,
    TemplateRenderError,
    DatabaseError,
    ConnectionError,
    WorkerError,
)

# =============================================================================
# Validators
# =============================================================================
from .validators import (
    EmailValidationResult,
    validate_email,
    validate_email_list,
    validate_html_content,
    validate_attachment,
    EmailValidation,
)

# =============================================================================
# Email Sender
# =============================================================================
from .sender import ZeptoMailer, Mailer, create_mailer

# =============================================================================
# Templates
# =============================================================================
from .templates import TemplateManager

# =============================================================================
# Queue System
# =============================================================================
from .queue import EmailQueue, get_queue, JobPriority

# =============================================================================
# Database
# =============================================================================
from .database import (
    Database,
    EmailJob,
    JobStatus,
    JobRepository,
    get_database,
    get_job_repository,
    get_rate_limiter,
)

# =============================================================================
# Worker
# =============================================================================
from .worker import Worker, run_worker

# =============================================================================
# Analytics
# =============================================================================
from .analytics import (
    Analytics,
    EmailMetrics,
    get_analytics,
)

# =============================================================================
# Health & Monitoring
# =============================================================================
from .health import (
    HealthMonitor,
    HealthStatus,
    ComponentHealth,
    SystemHealth,
    MetricsCollector,
    get_health_monitor,
    get_metrics,
)

# =============================================================================
# Preview & Rendering
# =============================================================================
from .preview import (
    EmailRenderer,
    EmailPreview,
    RenderedEmail,
    CSSInliner,
    get_renderer,
    get_preview,
)

# =============================================================================
# Campaigns
# =============================================================================
from .campaigns import (
    Campaign,
    CampaignStatus,
    CampaignManager,
    Variant,
    VariantType,
    get_campaign_manager,
)

# =============================================================================
# Webhooks
# =============================================================================
from .webhooks import (
    WebhookHandler,
    WebhookEvent,
    WebhookEventType,
    WebhookServer,
    get_webhook_handler,
)

# =============================================================================
# API Server
# =============================================================================
from .api import (
    BOBAPIServer,
    run_server,
)

# =============================================================================
# Scheduler (v2.2.0 Autonomous)
# =============================================================================
from .scheduler import (
    Scheduler,
    ScheduledTask,
    get_scheduler,
    start_scheduler,
)

# =============================================================================
# Audit Logging (v2.2.0 Autonomous)
# =============================================================================
from .audit import (
    AuditLogger,
    AuditAction,
    AuditSeverity,
    AuditEntry,
    get_audit_logger,
    audit,
)

# =============================================================================
# Input Sanitization (v2.2.0 Autonomous)
# =============================================================================
from .sanitize import (
    SanitizeResult,
    sanitize_email,
    sanitize_email_list,
    sanitize_subject,
    sanitize_html,
    sanitize_attachment,
    sanitize_attachments,
    sanitize_email_request,
    is_valid_email,
    clean_email,
    clean_subject,
    clean_html,
)

# =============================================================================
# Exports
# =============================================================================
__all__ = [
    # Version info
    "__version__",
    "__author__",
    "__license__",
    "__codename__",

    # Configuration
    "Settings",
    "settings",
    "get_settings",

    # Exceptions
    "BOBMailerError",
    "ConfigurationError",
    "MissingAPIKeyError",
    "InvalidConfigurationError",
    "ValidationError",
    "InvalidEmailError",
    "InvalidContentError",
    "APIError",
    "RateLimitError",
    "AuthenticationError",
    "ServerError",
    "NetworkError",
    "QueueError",
    "QueueFullError",
    "JobNotFoundError",
    "TemplateError",
    "TemplateNotFoundError",
    "TemplateRenderError",
    "DatabaseError",
    "ConnectionError",
    "WorkerError",

    # Validators
    "EmailValidationResult",
    "validate_email",
    "validate_email_list",
    "validate_html_content",
    "validate_attachment",
    "EmailValidation",

    # Mailer
    "ZeptoMailer",
    "Mailer",
    "create_mailer",

    # Templates
    "TemplateManager",

    # Queue
    "EmailQueue",
    "get_queue",
    "JobPriority",

    # Database
    "Database",
    "EmailJob",
    "JobStatus",
    "JobRepository",
    "get_database",
    "get_job_repository",
    "get_rate_limiter",

    # Worker
    "Worker",
    "run_worker",

    # Analytics
    "Analytics",
    "EmailMetrics",
    "get_analytics",

    # Health
    "HealthMonitor",
    "HealthStatus",
    "ComponentHealth",
    "SystemHealth",
    "MetricsCollector",
    "get_health_monitor",
    "get_metrics",

    # Preview
    "EmailRenderer",
    "EmailPreview",
    "RenderedEmail",
    "CSSInliner",
    "get_renderer",
    "get_preview",

    # Campaigns
    "Campaign",
    "CampaignStatus",
    "CampaignManager",
    "Variant",
    "VariantType",
    "get_campaign_manager",

    # Webhooks
    "WebhookHandler",
    "WebhookEvent",
    "WebhookEventType",
    "WebhookServer",
    "get_webhook_handler",

    # API
    "BOBAPIServer",
    "run_server",

    # Scheduler (v2.2.0)
    "Scheduler",
    "ScheduledTask",
    "get_scheduler",
    "start_scheduler",

    # Audit (v2.2.0)
    "AuditLogger",
    "AuditAction",
    "AuditSeverity",
    "AuditEntry",
    "get_audit_logger",
    "audit",

    # Sanitization (v2.2.0)
    "SanitizeResult",
    "sanitize_email",
    "sanitize_email_list",
    "sanitize_subject",
    "sanitize_html",
    "sanitize_attachment",
    "sanitize_attachments",
    "sanitize_email_request",
    "is_valid_email",
    "clean_email",
    "clean_subject",
    "clean_html",

    # Quick Functions
    "send",
    "enqueue",
    "start_worker",
    "start_api",
    "start_scheduler",
]


# =============================================================================
# Quick Functions
# =============================================================================

def send(to: str, subject: str, html: str, **kwargs):
    """
    Quick send function - Send email immediately

    Args:
        to: Recipient email address
        subject: Email subject
        html: HTML content
        **kwargs: Additional options (from_email, from_name, etc.)

    Returns:
        Send result dict

    Example:
        from src import send
        result = send("user@example.com", "Hello!", "<h1>Hi</h1>")
    """
    mailer = ZeptoMailer()
    return mailer.send(to=to, subject=subject, html=html, **kwargs)


def enqueue(to: str, subject: str, html: str, **kwargs):
    """
    Quick enqueue function - Add email to queue

    Args:
        to: Recipient email address
        subject: Email subject
        html: HTML content
        **kwargs: Additional options (priority, scheduled_at, etc.)

    Returns:
        EmailJob object

    Example:
        from src import enqueue
        job = enqueue("user@example.com", "Hello!", "<h1>Hi</h1>", priority=3)
    """
    queue = get_queue()
    return queue.enqueue(to=to, subject=subject, html=html, **kwargs)


def start_worker(**kwargs):
    """
    Quick function to start background worker

    Args:
        **kwargs: Worker options (poll_interval, max_jobs_per_cycle)

    Example:
        from src import start_worker
        start_worker()  # Blocks until interrupted
    """
    worker = Worker(**kwargs)
    worker.start()


def start_api(host: str = '0.0.0.0', port: int = 8080):
    """
    Quick function to start API server

    Args:
        host: Host to bind to
        port: Port to listen on

    Example:
        from src import start_api
        start_api(port=8080)  # Blocks until interrupted
    """
    run_server(host=host, port=port)
