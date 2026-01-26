"""
BOB Mailer - Queue System
Break Ordinary Boundaries

Enterprise Queue API backed by SQLite database
Inspired by Nishkaam Karma Yoga - Excellence without Attachment
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Callable
import logging

from .config import settings
from .database import (
    Database, EmailJob, JobStatus, JobPriority,
    JobRepository, get_database, get_job_repository, get_rate_limiter
)

logger = logging.getLogger(__name__)

# Re-export for convenience
__all__ = ['EmailQueue', 'EmailJob', 'JobStatus', 'JobPriority', 'get_queue']


class EmailQueue:
    """
    BOB Mailer Queue
    Break Ordinary Boundaries - Enterprise Email Queue

    High-level API for email job management backed by SQLite.

    Features:
    - Priority-based ordering (1=critical to 9=bulk)
    - Scheduled sending
    - Batch operations
    - Rate limiting
    - Event callbacks
    - Automatic retries with exponential backoff
    - Comprehensive statistics

    Example:
        queue = get_queue()
        job = queue.enqueue(
            to="user@example.com",
            subject="Welcome!",
            html="<h1>Hello World</h1>"
        )
    """

    def __init__(self):
        """Initialize queue with SQLite backend"""
        self.db = get_database()
        self.jobs = get_job_repository()
        self.rate_limiter = get_rate_limiter()

        # Event callbacks
        self._callbacks: Dict[str, List[Callable]] = {
            "job_created": [],
            "job_started": [],
            "job_completed": [],
            "job_failed": [],
            "job_retried": [],
        }

        logger.info("BOB EmailQueue initialized (SQLite backend)")

    def enqueue(
        self,
        to: List[str] | str,
        subject: str,
        html: str,
        text: str = None,
        priority: int = JobPriority.NORMAL.value,
        scheduled_at: str | datetime = None,
        **kwargs
    ) -> EmailJob:
        """
        Add email to queue

        Args:
            to: Recipient email(s) - single string or list
            subject: Email subject line
            html: HTML body content
            text: Plain text body (optional fallback)
            priority: 1-9 (1=critical, 5=normal, 9=bulk)
            scheduled_at: When to send (ISO string or datetime)
            **kwargs: Additional options:
                - cc: List of CC recipients
                - bcc: List of BCC recipients
                - from_email: Override sender email
                - from_name: Override sender name
                - reply_to: Reply-to address
                - track_clicks: Enable click tracking (default True)
                - track_opens: Enable open tracking (default True)
                - client_reference: Custom reference ID
                - template: Template name
                - template_data: Template variables dict
                - tags: List of tags for categorization
                - metadata: Custom metadata dict

        Returns:
            Created EmailJob instance

        Example:
            # Simple email
            job = queue.enqueue(
                to="user@example.com",
                subject="Hello!",
                html="<h1>Welcome</h1>"
            )

            # High priority with scheduling
            job = queue.enqueue(
                to=["user1@example.com", "user2@example.com"],
                subject="Urgent Alert",
                html="<p>Important notification</p>",
                priority=JobPriority.CRITICAL.value,
                scheduled_at=datetime.utcnow() + timedelta(hours=1)
            )
        """
        # Normalize recipients
        if isinstance(to, str):
            to = [to]

        # Normalize scheduled_at
        if isinstance(scheduled_at, datetime):
            scheduled_at = scheduled_at.isoformat()

        # Determine initial status
        status = JobStatus.SCHEDULED.value if scheduled_at else JobStatus.PENDING.value

        # Create job
        job = EmailJob(
            to=to,
            subject=subject,
            html=html,
            text=text,
            priority=max(1, min(9, priority)),
            scheduled_at=scheduled_at,
            status=status,
            max_retries=kwargs.pop('max_retries', settings.max_retries),
            **kwargs
        )

        # Persist to database
        self.jobs.create(job)
        self._trigger("job_created", job)

        logger.info(f"Job {job.id[:8]} enqueued -> {len(to)} recipients, priority={priority}")
        return job

    def enqueue_many(self, jobs_data: List[Dict]) -> List[EmailJob]:
        """
        Enqueue multiple independent emails

        Args:
            jobs_data: List of dicts with enqueue() parameters

        Returns:
            List of created EmailJob instances
        """
        jobs = []
        for data in jobs_data:
            job = self.enqueue(**data)
            jobs.append(job)
        return jobs

    def enqueue_batch(
        self,
        recipients: List[Dict],
        subject: str,
        html: str,
        priority: int = JobPriority.BULK.value,
        **common_kwargs
    ) -> tuple[str, List[EmailJob]]:
        """
        Enqueue batch of personalized emails

        Args:
            recipients: List of recipient dicts:
                - email: Recipient email (required)
                - name: Recipient name (optional)
                - data: Personalization data dict (optional)
            subject: Subject template (use {name}, {key} for personalization)
            html: HTML template (use {name}, {key} for personalization)
            priority: Default priority (default: BULK)
            **common_kwargs: Common options for all jobs

        Returns:
            Tuple of (batch_id, list of jobs)

        Example:
            batch_id, jobs = queue.enqueue_batch(
                recipients=[
                    {"email": "john@example.com", "name": "John", "data": {"plan": "Pro"}},
                    {"email": "jane@example.com", "name": "Jane", "data": {"plan": "Basic"}},
                ],
                subject="Welcome {name}!",
                html="<p>Hi {name}, your {plan} plan is ready.</p>"
            )
        """
        batch_id = str(uuid.uuid4())
        jobs = []

        for recipient in recipients:
            email = recipient.get('email') or recipient.get('to')
            if not email:
                continue

            name = recipient.get('name', '')
            data = recipient.get('data', {})

            # Build personalization context
            context = {'name': name, **data}

            # Personalize subject and html
            try:
                personalized_subject = subject.format(**context) if '{' in subject else subject
                personalized_html = html.format(**context) if '{' in html else html
            except KeyError:
                # If placeholder missing, use as-is
                personalized_subject = subject
                personalized_html = html

            job = self.enqueue(
                to=email,
                subject=personalized_subject,
                html=personalized_html,
                priority=priority,
                batch_id=batch_id,
                metadata={'recipient_name': name, **data},
                **common_kwargs
            )
            jobs.append(job)

        logger.info(f"Batch {batch_id[:8]} created with {len(jobs)} jobs")
        return batch_id, jobs

    def dequeue(self) -> Optional[EmailJob]:
        """
        Get next job ready for processing

        Respects rate limits and returns None if limited.
        Jobs are returned in priority order (lower number = higher priority).

        Returns:
            EmailJob ready for sending, or None
        """
        # Check rate limits first
        if not self.rate_limiter.is_allowed():
            logger.debug("Rate limited, waiting...")
            return None

        job = self.jobs.get_next_pending()
        if job:
            job.status = JobStatus.PROCESSING.value
            job.started_at = datetime.utcnow().isoformat()
            self.jobs.update(job)
            self._trigger("job_started", job)

        return job

    def complete(self, job: EmailJob, result: Dict = None, request_id: str = None):
        """
        Mark job as successfully completed

        Args:
            job: The completed job
            result: API response data
            request_id: ZeptoMail request ID for tracking
        """
        job.status = JobStatus.COMPLETED.value
        job.completed_at = datetime.utcnow().isoformat()
        job.result = result
        job.request_id = request_id
        self.jobs.update(job)
        self._trigger("job_completed", job)
        logger.info(f"Job {job.id[:8]} completed (request_id: {request_id})")

    def fail(self, job: EmailJob, error: str, retry: bool = True):
        """
        Mark job as failed, with optional automatic retry

        Args:
            job: The failed job
            error: Error message/description
            retry: Whether to retry (default True)

        Retry uses exponential backoff: delay * (backoff ^ retry_count)
        """
        job.error = error
        job.retries += 1

        if retry and job.retries < job.max_retries:
            # Calculate exponential backoff delay
            delay = settings.retry_delay * (settings.retry_backoff ** (job.retries - 1))
            delay = min(delay, settings.retry_max_delay)

            job.status = JobStatus.PENDING.value
            job.scheduled_at = (datetime.utcnow() + timedelta(seconds=delay)).isoformat()
            self.jobs.update(job)
            self._trigger("job_retried", job)
            logger.warning(f"Job {job.id[:8]} retry {job.retries}/{job.max_retries} in {delay:.1f}s")
        else:
            job.status = JobStatus.FAILED.value
            job.completed_at = datetime.utcnow().isoformat()
            self.jobs.update(job)
            self._trigger("job_failed", job)
            logger.error(f"Job {job.id[:8]} failed permanently: {error}")

    def cancel(self, job_id: str) -> bool:
        """
        Cancel a pending or scheduled job

        Args:
            job_id: Job ID to cancel

        Returns:
            True if cancelled, False if not found or already processed
        """
        job = self.jobs.get(job_id)
        if job and job.status in [JobStatus.PENDING.value, JobStatus.SCHEDULED.value]:
            job.status = JobStatus.CANCELLED.value
            self.jobs.update(job)
            logger.info(f"Job {job_id[:8]} cancelled")
            return True
        return False

    def get_job(self, job_id: str) -> Optional[EmailJob]:
        """Get job by ID"""
        return self.jobs.get(job_id)

    def get_batch(self, batch_id: str) -> List[EmailJob]:
        """Get all jobs in a batch"""
        return self.jobs.get_by_batch(batch_id)

    def get_jobs(self, status: str = None, limit: int = 100, offset: int = 0) -> List[EmailJob]:
        """
        Get jobs with optional filtering

        Args:
            status: Filter by status (pending, completed, failed, etc.)
            limit: Max jobs to return
            offset: Pagination offset
        """
        if status:
            return self.jobs.get_by_status(status, limit, offset)
        else:
            # Get all statuses combined
            all_jobs = []
            for s in [status.value for status in JobStatus]:
                all_jobs.extend(self.jobs.get_by_status(s, limit, offset))
            return sorted(all_jobs, key=lambda j: j.created_at, reverse=True)[:limit]

    def pending_count(self) -> int:
        """Get count of pending + scheduled jobs"""
        stats = self.jobs.count_by_status()
        return stats.get(JobStatus.PENDING.value, 0) + stats.get(JobStatus.SCHEDULED.value, 0)

    def stats(self) -> Dict[str, Any]:
        """Get comprehensive queue statistics"""
        return self.jobs.get_statistics()

    def cleanup(self, days: int = 30) -> int:
        """
        Delete old completed/failed/cancelled jobs

        Args:
            days: Delete jobs older than N days

        Returns:
            Number of jobs deleted
        """
        return self.jobs.cleanup_old_jobs(days)

    def on(self, event: str, callback: Callable[[EmailJob], None]):
        """
        Register event callback

        Available events:
        - job_created: When job is enqueued
        - job_started: When job begins processing
        - job_completed: When job succeeds
        - job_failed: When job fails permanently
        - job_retried: When job is scheduled for retry

        Args:
            event: Event name
            callback: Function receiving EmailJob
        """
        if event in self._callbacks:
            self._callbacks[event].append(callback)
        else:
            raise ValueError(f"Unknown event: {event}. Valid: {list(self._callbacks.keys())}")

    def _trigger(self, event: str, job: EmailJob):
        """Trigger event callbacks"""
        for callback in self._callbacks.get(event, []):
            try:
                callback(job)
            except Exception as e:
                logger.error(f"Callback error for {event}: {e}")


# Global queue instance
_queue: Optional[EmailQueue] = None


def get_queue() -> EmailQueue:
    """Get global queue instance"""
    global _queue
    if _queue is None:
        _queue = EmailQueue()
    return _queue
