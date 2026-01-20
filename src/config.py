"""
Configuration Management for BOB Mailer

Loads environment variables and provides configuration access
"""

import os
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application Settings"""

    # Application
    app_name: str = "BOB-Mailer"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Email Provider
    email_provider: Literal["sendgrid", "zepomail", "ses", "smtp"] = "sendgrid"

    # SendGrid
    sendgrid_api_key: str = ""
    sendgrid_from_email: str = "noreply@example.com"
    sendgrid_from_name: str = "ABC Steps"

    # ZeptoMail
    zepomail_api_key: str = ""
    zepomail_from_email: str = "noreply@example.com"

    # AWS SES
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"

    # SMTP Fallback
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # Queue
    redis_url: str = "redis://localhost:6379/0"
    queue_name: str = "bob-mailer"
    enable_queue: bool = True

    # Features
    enable_webhooks: bool = False
    webhook_secret: str = ""

    # Rate Limiting
    rate_limit_per_minute: int = 10
    rate_limit_per_hour: int = 100

    # NCERT Integration
    ncert_base_url: str = "http://localhost:3002"
    ncert_api_key: str = ""

    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings"""
    return settings


# For backward compatibility
Config = Settings
