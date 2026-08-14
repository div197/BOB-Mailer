"""
BOB Mailer - Queue System
Break Ordinary Boundaries

Enterprise Queue API backed by SQLite database
Inspired by Nishkaam Karma Yoga - Excellence without Attachment
"""

import uuid
from datetime import datetime, timedelta
from typing import Any
from collections.abc import Callable
import logging

from .config import settings
from .database import (
    EmailJob, JobStatus, JobPriority,
    get_database, get_job_repository, get_rate_limiter
)
from .exceptions import QueueFullError, ValidationError
from .sanitize import sanitize_email_request
from .template_artifacts import validate_template_artifact_reference
from .time_utils import utc_iso, utc_now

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
        self._callbacks: dict[str, list[Callable]] = {
            "job_created": [],
            "job_started": [],
            "job_completed": [],
            "job_failed": [],
            "job_retried": [],
        }

        logger.info("BOB EmailQueue initialized (SQLite backend)")

    def enqueue(
        self,
        to: list[str] | str,
        subject: str,
        html: str,
        text: str = None,
        priority: int = JobPriority.NORMAL.value,
        scheduled_at: str | datetime = None,
        template_artifact_id: str | None = None,
        template_artifact_revision: int | None = None,
        template_artifact_sha256: str | None = None,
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
                - template_artifact_id: Immutable compiled-template identity
                - template_artifact_revision: Published artifact revision
                - template_artifact_sha256: Content hash for the artifact revision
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
                scheduled_at=utc_now() + timedelta(hours=1)
            )
        """
        # Normalize recipients
        if isinstance(to, str):
            to = [to]
        else:
            to = list(to or [])

        # Validate before persistence.  Queueing is a delivery boundary, so
        # invalid data must not be allowed to wait until a worker is live.
        validation = sanitize_email_request(
            to=to,
            subject=subject,
            html=html,
            text=text,
            cc=kwargs.get('cc'),
            bcc=kwargs.get('bcc'),
            attachments=kwargs.get('attachments'),
        )
        if not validation.valid:
            raise ValidationError(
                "Invalid email request",
                field="email_request",
                errors=validation.errors,
                warnings=validation.warnings,
            )

        sanitized = validation.value
        to = sanitized.get('to', to)
        subject = sanitized.get('subject', subject)
        html = sanitized.get('html', html or '')
        text = sanitized.get('text', text)
        for field_name in ('cc', 'bcc', 'attachments'):
            if field_name in sanitized:
                kwargs[field_name] = sanitized[field_name]

        try:
            priority = int(priority)
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                "Priority must be an integer from 1 to 9",
                field="priority",
                value=priority,
            ) from exc

        try:
            artifact_reference = validate_template_artifact_reference(
                template_artifact_id,
                template_artifact_revision,
                template_artifact_sha256,
            )
        except ValueError as exc:
            raise ValidationError(
                "Invalid template artifact reference",
                field="template_artifact",
                reason=str(exc),
            ) from exc

        if self.jobs.count_active() >= settings.max_queue_size:
            raise QueueFullError(settings.max_queue_size)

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
            template_artifact_id=(
                artifact_reference.artifact_id if artifact_reference else None
            ),
            template_artifact_revision=(
                artifact_reference.revision if artifact_reference else None
            ),
            template_artifact_sha256=(
                artifact_reference.content_sha256 if artifact_reference else None
            ),
            **kwargs
        )

        # Persist to database
        self.jobs.create(job)
        self._trigger("job_created", job)

        logger.info(f"Job {job.id[:8]} enqueued -> {len(to)} recipients, priority={priority}")
        return job

    def enqueue_many(self, jobs_data: list[dict]) -> list[EmailJob]:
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
        recipients: list[dict],
        subject: str,
        html: str,
        priority: int = JobPriority.BULK.value,
        **common_kwargs
    ) -> tuple[str, list[EmailJob]]:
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

    def dequeue(self, worker_id: str = None) -> EmailJob | None:
        """
        Get next job ready for processing

        Respects rate limits and returns None if limited.
        Jobs are returned in priority order (lower number = higher priority).

        Returns:
            EmailJob ready for sending, or None
        """
        job = self.jobs.claim_next_pending(
            worker_id=worker_id or "anonymous-worker",
            lease_seconds=settings.worker_lease_seconds,
        )
        if not job:
            return None

        # Reserve quota only after ownership is established. If another
        # worker won the race, no rate-limit token is consumed; if quota is
        # exhausted, return this lease to pending without touching provider
        # state.
        if not self.rate_limiter.is_allowed():
            self.jobs.release_claim(job.id, job.worker_id or "anonymous-worker")
            logger.debug("Rate limited, released claimed job")
            return None

        self._trigger("job_started", job)

        return job

    def complete(self, job: EmailJob, result: dict = None, request_id: str = None):
        """
        Mark local processing as successfully submitted to the provider.

        Args:
            job: The submitted job
            result: API response data
            request_id: ZeptoMail request ID for tracking
        """
        job.status = JobStatus.SUBMITTED.value
        job.submitted_at = utc_iso()
        # Keep the legacy field populated for clients that only understand v2.
        job.completed_at = job.submitted_at
        job.result = result
        job.request_id = request_id
        job.lease_until = None
        job.worker_id = None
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
            job.scheduled_at = utc_iso(utc_now() + timedelta(seconds=delay))
            job.lease_until = None
            job.worker_id = None
            self.jobs.update(job)
            self._trigger("job_retried", job)
            logger.warning(f"Job {job.id[:8]} retry {job.retries}/{job.max_retries} in {delay:.1f}s")
        else:
            job.status = JobStatus.FAILED.value
            job.completed_at = utc_iso()
            job.lease_until = None
            job.worker_id = None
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
            job.completed_at = utc_iso()
            job.worker_id = None
            job.lease_until = None
            self.jobs.update(job)
            logger.info(f"Job {job_id[:8]} cancelled")
            return True
        return False

    def cancel_by_client_reference_prefix(self, prefix: str, reason: str = "cancelled") -> int:
        """Cancel queued jobs belonging to a campaign or other scope.

        The prefix is bound as a SQL value; callers cannot inject an SQL
        identifier.  Processing jobs are intentionally left alone because a
        provider request may already be in flight.
        """
        with self.db.connection() as conn:
            cursor = conn.execute("""
                UPDATE email_jobs
                SET status = ?, completed_at = ?, error = ?,
                    worker_id = NULL, lease_until = NULL
                WHERE client_reference LIKE ?
                AND status IN (?, ?, ?)
            """, (
                JobStatus.CANCELLED.value,
                utc_iso(),
                reason,
                f"{prefix}%",
                JobStatus.PENDING.value,
                JobStatus.SCHEDULED.value,
                JobStatus.RETRYING.value,
            ))
            conn.commit()
            return cursor.rowcount

    def get_job(self, job_id: str) -> EmailJob | None:
        """Get job by ID"""
        return self.jobs.get(job_id)

    def get_batch(self, batch_id: str) -> list[EmailJob]:
        """Get all jobs in a batch"""
        return self.jobs.get_by_batch(batch_id)

    def get_jobs(self, status: str = None, limit: int = 100, offset: int = 0) -> list[EmailJob]:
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
        return sum(
            stats.get(state.value, 0)
            for state in (
                JobStatus.PENDING,
                JobStatus.SCHEDULED,
                JobStatus.PROCESSING,
                JobStatus.RETRYING,
            )
        )

    def stats(self) -> dict[str, Any]:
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
_queue: EmailQueue | None = None


def get_queue() -> EmailQueue:
    """Get global queue instance"""
    global _queue
    if _queue is None:
        _queue = EmailQueue()
    return _queue
