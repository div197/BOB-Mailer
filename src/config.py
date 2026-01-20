"""
Configuration Management for BOB Mailer
State-of-the-Art ZeptoMail Integration (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

import os
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application Settings - Optimized for ZeptoMail"""

    # Application
    app_name: str = "BOB-Mailer"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    # ZeptoMail Configuration (Primary Provider)
    zepomail_api_key: str = Field(
        default="",
        description="ZeptoMail Send Mail Token"
    )
    zepomail_from_email: str = Field(
        default="noreply@example.com",
        description="Verified sender email address"
    )
    zepomail_from_name: str = Field(
        default="Divyanshu (ABC Steps)",
        description="Sender display name"
    )
    zepomail_api_url: str = Field(
        default="https://api.zeptomail.com/v1.1/email",
        description="ZeptoMail API endpoint"
    )

    # Email Features
    enable_click_tracking: bool = True
    enable_open_tracking: bool = True
    enable_reply_tracking: bool = False

    # Queue (Optional - for future use)
    enable_queue: bool = False
    queue_backend: str = "memory"  # Options: memory, redis

    # NCERT Integration (Optional)
    ncert_base_url: str = "http://localhost:3002"
    ncert_api_key: str = ""

    # Rate Limiting
    rate_limit_per_minute: int = 60
    rate_limit_per_hour: int = 1000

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
