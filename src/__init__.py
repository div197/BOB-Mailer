"""
BOB Mailer - State-of-the-Art Email System
Optimized exclusively for ZeptoMail API (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

__version__ = "1.0.0"
__author__ = "Divyanshu Singh Chouhan"
__license__ = "MIT"

from .config import Settings, settings, get_settings
from .sender import ZeptoMailer, Mailer
from .templates import TemplateManager

__all__ = [
    # Settings
    "Settings",
    "settings",
    "get_settings",
    # Mailer
    "ZeptoMailer",
    "Mailer",
    # Templates
    "TemplateManager",
]
