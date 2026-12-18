"""
BOB Mailer - Break Ordinary Boundaries
Enterprise-Grade Autonomous Email System (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    BOB Mailer Configuration
    Break Ordinary Boundaries - Enterprise Email System
    """

    # ===========================================
    # APPLICATION SETTINGS
    # ===========================================
    app_name: str = "BOB-Mailer"
    app_env: str = Field(default="development", description="Environment: development, staging, production")
    debug: bool = False
    log_level: str = "INFO"

    # ===========================================
    # ZEPTOMAIL CONFIGURATION (Primary Provider)
    # ===========================================
    email_provider: str = Field(
        default="zeptomail",
        description="Registered provider adapter name (zeptomail, smtp)"
    )
    zeptomail_api_key: str = Field(
        default="",
        description="ZeptoMail Send Mail Token (Zoho-enczapikey)",
        validation_alias=AliasChoices("ZEPTOMAIL_API_KEY", "ZEPOMAIL_API_KEY"),
        repr=False
    )
    zeptomail_from_email: str = Field(
        default="noreply@example.com",
        description="Verified sender email address",
        validation_alias=AliasChoices("ZEPTOMAIL_FROM_EMAIL", "ZEPOMAIL_FROM_EMAIL"),
    )
    zeptomail_from_name: str = Field(
        default="BOB Mailer",
        description="Sender display name",
        validation_alias=AliasChoices("ZEPTOMAIL_FROM_NAME", "ZEPOMAIL_FROM_NAME"),
    )
    zeptomail_api_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email",
        description="ZeptoMail API endpoint (India: .in, US: .com)",
        validation_alias=AliasChoices("ZEPTOMAIL_API_URL", "ZEPOMAIL_API_URL"),
    )
    zeptomail_batch_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email/batch",
        description="ZeptoMail Batch API endpoint",
        validation_alias=AliasChoices("ZEPTOMAIL_BATCH_URL", "ZEPOMAIL_BATCH_URL"),
    )
    zeptomail_template_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email/template",
        description="ZeptoMail Template API endpoint",
        validation_alias=AliasChoices("ZEPTOMAIL_TEMPLATE_URL", "ZEPOMAIL_TEMPLATE_URL"),
    )

    # ===========================================
    # SMTP PROVIDER CONFIGURATION (Optional / Local Mailpit)
    # ===========================================
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_use_tls: bool = False
    smtp_use_ssl: bool = False
    smtp_timeout: float = 15.0
    smtp_from_email: str = ""
    smtp_from_name: str = ""

    # ===========================================
    # EMAIL TRACKING & FEATURES
    # ===========================================
    enable_click_tracking: bool = True
    enable_open_tracking: bool = True
    enable_reply_tracking: bool = False

    # ===========================================
    # QUEUE CONFIGURATION
    # ===========================================
    enable_queue: bool = True
    queue_backend: str = Field(default="sqlite", description="Options: sqlite")
    queue_name: str = "bob_mailer_queue"
    max_queue_size: int = 10000
    worker_concurrency: int = 4

    # ===========================================
    # RETRY CONFIGURATION
    # ===========================================
    max_retries: int = 3
    retry_delay: float = 1.0  # seconds
    retry_backoff: float = 2.0  # exponential multiplier
    retry_max_delay: float = 60.0  # max delay between retries

    # ===========================================
    # RATE LIMITING
    # ===========================================
    rate_limit_enabled: bool = True
    rate_limit_per_second: int = 10
    rate_limit_per_minute: int = 100
    rate_limit_per_hour: int = 2000
    rate_limit_per_day: int = 10000

    # ===========================================
    # BATCH SENDING
    # ===========================================
    batch_size: int = 100  # max recipients per batch
    batch_delay: float = 0.5  # delay between batches (seconds)

    # ===========================================
    # SCHEDULING
    # ===========================================
    enable_scheduling: bool = True
    scheduler_check_interval: int = 10  # seconds

    # ===========================================
    # WEBHOOKS
    # ===========================================
    enable_webhooks: bool = False
    webhook_url: str = ""
    webhook_secret: str = Field(default="", repr=False)
    webhook_events: str = "sent,delivered,opened,clicked,bounced,complained"

    # ===========================================
    # STORAGE & PERSISTENCE
    # ===========================================
    storage_backend: str = Field(default="sqlite", description="Options: sqlite")
    database_url: str = "sqlite:///bob_mailer.db"

    # ===========================================
    # TEMPLATES
    # ===========================================
    templates_dir: str = "templates"
    default_template: str = "default"

    # ===========================================
    # MONITORING & HEALTH
    # ===========================================
    enable_health_check: bool = True
    health_check_interval: int = 60  # seconds
    metrics_enabled: bool = True

    # ===========================================
    # NCERT INTEGRATION (Optional)
    # ===========================================
    ncert_base_url: str = "http://localhost:3002"
    ncert_api_key: str = Field(default="", repr=False)

    # ===========================================
    # API SECURITY & REQUEST LIMITS (v3.0)
    # ===========================================
    api_host: str = "127.0.0.1"
    api_port: int = 8080
    api_auth_required: bool = True
    api_auth_token: str = Field(default="", repr=False)
    api_cors_origins: str = ""
    api_max_body_bytes: int = 1_000_000
    api_request_timeout: float = 30.0
    api_rate_limit_per_minute: int = 120
    public_base_url: str = ""
    unsubscribe_token_ttl_seconds: int = 31_536_000  # 365 days

    # ===========================================
    # WORKER & RETENTION (v3.0+)
    # ===========================================
    worker_poll_interval: float = 1.0
    worker_max_jobs_per_cycle: int = 10
    worker_lease_seconds: int = 300
    job_retention_days: int = 30
    idempotency_ttl_seconds: int = 86400

    # ===========================================
    # WEBHOOK SECURITY (v3.0)
    # ===========================================
    webhook_signature_ttl_seconds: int = 300
    webhook_require_signature: bool = True
    webhook_allow_legacy_signature: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings"""
    return settings


# Backward compatibility
Config = Settings
