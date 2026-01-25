"""
BOB Mailer - Break Ordinary Boundaries
Enterprise Email System (2026)

Dedicated to: Surendra Singh Chouhan
Philosophy: Nishkaam Karma Yoga (Selfless Service)
"""

__version__ = "2.0.0"
__author__ = "Divyanshu Singh Chouhan"
__license__ = "MIT"
__codename__ = "Break Ordinary Boundaries"

# Configuration
from .config import Settings, settings, get_settings

# Email Sender
from .sender import ZeptoMailer, Mailer, create_mailer

# Templates
from .templates import TemplateManager

# Queue System
from .queue import EmailQueue, get_queue, JobPriority

# Database
from .database import (
    Database,
    EmailJob,
    JobStatus,
    JobRepository,
    get_database,
    get_job_repository,
    get_rate_limiter,
)

# Worker
from .worker import Worker, run_worker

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
]


def send(to, subject, html, **kwargs):
    """
    Quick send function

    Example:
        import bob_mailer
        bob_mailer.send("user@example.com", "Hello!", "<h1>Hi</h1>")
    """
    mailer = ZeptoMailer()
    return mailer.send(to=to, subject=subject, html=html, **kwargs)


def enqueue(to, subject, html, **kwargs):
    """
    Quick enqueue function

    Example:
        import bob_mailer
        job = bob_mailer.enqueue("user@example.com", "Hello!", "<h1>Hi</h1>")
    """
    queue = get_queue()
    return queue.enqueue(to=to, subject=subject, html=html, **kwargs)
