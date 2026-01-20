"""
BOB Mailer - Specialized Email System for BOB-Suru

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

__version__ = "0.1.0"
__author__ = "Divyanshu Singh Chouhan"
__license__ = "MIT"

from .config import Config
from .sender import Mailer
from .templates import TemplateManager

__all__ = [
    "Config",
    "Mailer",
    "TemplateManager",
]
