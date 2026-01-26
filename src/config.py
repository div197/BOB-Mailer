"""
BOB Mailer - Break Ordinary Boundaries
Enterprise-Grade Autonomous Email System (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

import os
from typing import Optional, List
from pydantic import Field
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
    zepomail_api_key: str = Field(
        default="",
        description="ZeptoMail Send Mail Token (Zoho-enczapikey)"
    )
    zepomail_from_email: str = Field(
        default="noreply@example.com",
        description="Verified sender email address"
    )
    zepomail_from_name: str = Field(
        default="BOB Mailer",
        description="Sender display name"
    )
    zepomail_api_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email",
        description="ZeptoMail API endpoint (India: .in, US: .com)"
    )
    zepomail_batch_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email/batch",
        description="ZeptoMail Batch API endpoint"
    )
    zepomail_template_url: str = Field(
        default="https://api.zeptomail.in/v1.1/email/template",
        description="ZeptoMail Template API endpoint"
    )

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
    queue_backend: str = Field(default="sqlite", description="Options: memory, sqlite")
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
    webhook_secret: str = ""
    webhook_events: str = "sent,delivered,opened,clicked,bounced,complained"

    # ===========================================
    # STORAGE & PERSISTENCE
    # ===========================================
    storage_backend: str = Field(default="memory", description="Options: memory, sqlite, postgres")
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
    ncert_api_key: str = ""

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
