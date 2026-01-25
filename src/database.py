"""
BOB Mailer - Database Module
Break Ordinary Boundaries

Enterprise-grade SQLite database with Repository Pattern
Inspired by Nishkaam Karma Yoga - Excellence in Action
"""

import sqlite3
import json
import uuid
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, TypeVar, Generic
from enum import Enum
from pathlib import Path
import logging

from .config import settings

logger = logging.getLogger(__name__)

# Type variable for generic repository
T = TypeVar('T')


class JobStatus(Enum):
    """Email job lifecycle states"""
    PENDING = "pending"
    SCHEDULED = "scheduled"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class JobPriority(Enum):
    """Job priority levels"""
    CRITICAL = 1
    HIGH = 3
    NORMAL = 5
    LOW = 7
    BULK = 9


@dataclass
class EmailJob:
    """
    Email Job Entity
    Represents a single email sending task in the system
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    # Recipients
    to: List[str] = field(default_factory=list)
    cc: Optional[List[str]] = None
    bcc: Optional[List[str]] = None

    # Content
    subject: str = ""
    html: str = ""
    text: Optional[str] = None

    # Sender override
    from_email: Optional[str] = None
    from_name: Optional[str] = None
    reply_to: Optional[str] = None

    # Template support
    template: Optional[str] = None
    template_data: Optional[Dict] = None

    # Attachments
    attachments: Optional[List[Dict]] = None

    # Tracking
    track_clicks: bool = True
    track_opens: bool = True
    client_reference: Optional[str] = None

    # Job control
    priority: int = JobPriority.NORMAL.value
    status: str = JobStatus.PENDING.value
    retries: int = 0
    max_retries: int = 3

    # Timestamps
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    scheduled_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

    # Results
    result: Optional[Dict] = None
    error: Optional[str] = None
    request_id: Optional[str] = None

    # Metadata
    tags: Optional[List[str]] = None
    metadata: Optional[Dict] = None
    batch_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary"""
        data = asdict(self)
        # Convert lists/dicts to JSON strings for storage
        for key in ['to', 'cc', 'bcc', 'attachments', 'template_data', 'result', 'tags', 'metadata']:
            if data.get(key) is not None:
                data[key] = json.dumps(data[key])
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EmailJob':
        """Deserialize from dictionary"""
        # Convert JSON strings back to objects
        for key in ['to', 'cc', 'bcc', 'attachments', 'template_data', 'result', 'tags', 'metadata']:
            if data.get(key) and isinstance(data[key], str):
                try:
                    data[key] = json.loads(data[key])
                except json.JSONDecodeError:
                    pass
        return cls(**data)

    def is_ready(self) -> bool:
        """Check if job is ready for processing"""
        if self.status not in [JobStatus.PENDING.value, JobStatus.SCHEDULED.value]:
            return False
        if self.scheduled_at:
            return datetime.fromisoformat(self.scheduled_at) <= datetime.utcnow()
        return True


@dataclass
class EmailEvent:
    """
    Email Event Entity
    Tracks delivery events (sent, delivered, opened, clicked, bounced)
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    job_id: str = ""
    event_type: str = ""  # sent, delivered, opened, clicked, bounced, complained
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    recipient: Optional[str] = None
    metadata: Optional[Dict] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        if data.get('metadata'):
            data['metadata'] = json.dumps(data['metadata'])
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EmailEvent':
        if data.get('metadata') and isinstance(data['metadata'], str):
            data['metadata'] = json.loads(data['metadata'])
        return cls(**data)


class Database:
    """
    BOB Mailer Database
    Thread-safe SQLite database with connection pooling
    """

    # SQL Schema
    SCHEMA = """
    -- Email Jobs Table
    CREATE TABLE IF NOT EXISTS email_jobs (
        id TEXT PRIMARY KEY,
        to_recipients TEXT NOT NULL,
        cc TEXT,
        bcc TEXT,
        subject TEXT NOT NULL,
        html TEXT NOT NULL,
        text TEXT,
        from_email TEXT,
        from_name TEXT,
        reply_to TEXT,
        template TEXT,
        template_data TEXT,
        attachments TEXT,
        track_clicks INTEGER DEFAULT 1,
        track_opens INTEGER DEFAULT 1,
        client_reference TEXT,
        priority INTEGER DEFAULT 5,
        status TEXT DEFAULT 'pending',
        retries INTEGER DEFAULT 0,
        max_retries INTEGER DEFAULT 3,
        created_at TEXT NOT NULL,
        scheduled_at TEXT,
        started_at TEXT,
        completed_at TEXT,
        result TEXT,
        error TEXT,
        request_id TEXT,
        tags TEXT,
        metadata TEXT,
        batch_id TEXT
    );

    -- Indexes for performance
    CREATE INDEX IF NOT EXISTS idx_jobs_status ON email_jobs(status);
    CREATE INDEX IF NOT EXISTS idx_jobs_priority ON email_jobs(priority);
    CREATE INDEX IF NOT EXISTS idx_jobs_scheduled ON email_jobs(scheduled_at);
    CREATE INDEX IF NOT EXISTS idx_jobs_batch ON email_jobs(batch_id);
    CREATE INDEX IF NOT EXISTS idx_jobs_created ON email_jobs(created_at);

    -- Email Events Table (for tracking)
    CREATE TABLE IF NOT EXISTS email_events (
        id TEXT PRIMARY KEY,
        job_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        recipient TEXT,
        metadata TEXT,
        FOREIGN KEY (job_id) REFERENCES email_jobs(id)
    );

    CREATE INDEX IF NOT EXISTS idx_events_job ON email_events(job_id);
    CREATE INDEX IF NOT EXISTS idx_events_type ON email_events(event_type);

    -- Statistics Table (aggregated metrics)
    CREATE TABLE IF NOT EXISTS statistics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL UNIQUE,
        total_sent INTEGER DEFAULT 0,
        total_delivered INTEGER DEFAULT 0,
        total_opened INTEGER DEFAULT 0,
        total_clicked INTEGER DEFAULT 0,
        total_bounced INTEGER DEFAULT 0,
        total_failed INTEGER DEFAULT 0
    );

    CREATE INDEX IF NOT EXISTS idx_stats_date ON statistics(date);

    -- Rate Limit Tracking
    CREATE TABLE IF NOT EXISTS rate_limits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        window_key TEXT NOT NULL UNIQUE,
        count INTEGER DEFAULT 0,
        window_start TEXT NOT NULL
    );
    """

    def __init__(self, db_path: str = None):
        """
        Initialize database

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path or settings.database_url.replace('sqlite:///', '')
        self._local = threading.local()
        self._init_db()
        logger.info(f"BOB Database initialized: {self.db_path}")

    def _init_db(self):
        """Initialize database schema"""
        with self.connection() as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()

    @contextmanager
    def connection(self):
        """Get thread-local database connection"""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=30.0
            )
            self._local.connection.row_factory = sqlite3.Row
            # Enable WAL mode for better concurrency
            self._local.connection.execute("PRAGMA journal_mode=WAL")
            self._local.connection.execute("PRAGMA synchronous=NORMAL")

        try:
            yield self._local.connection
        except Exception as e:
            self._local.connection.rollback()
            raise

    def close(self):
        """Close database connection"""
        if hasattr(self._local, 'connection') and self._local.connection:
            self._local.connection.close()
            self._local.connection = None


class JobRepository:
    """
    Email Job Repository
    Data access layer for email jobs with advanced querying
    """

    def __init__(self, db: Database):
        self.db = db

    def create(self, job: EmailJob) -> EmailJob:
        """Create new job"""
        data = job.to_dict()

        with self.db.connection() as conn:
            conn.execute("""
                INSERT INTO email_jobs (
                    id, to_recipients, cc, bcc, subject, html, text,
                    from_email, from_name, reply_to, template, template_data,
                    attachments, track_clicks, track_opens, client_reference,
                    priority, status, retries, max_retries, created_at,
                    scheduled_at, started_at, completed_at, result, error,
                    request_id, tags, metadata, batch_id
                ) VALUES (
                    :id, :to, :cc, :bcc, :subject, :html, :text,
                    :from_email, :from_name, :reply_to, :template, :template_data,
                    :attachments, :track_clicks, :track_opens, :client_reference,
                    :priority, :status, :retries, :max_retries, :created_at,
                    :scheduled_at, :started_at, :completed_at, :result, :error,
                    :request_id, :tags, :metadata, :batch_id
                )
            """, data)
            conn.commit()

        logger.debug(f"Created job {job.id[:8]}")
        return job

    def get(self, job_id: str) -> Optional[EmailJob]:
        """Get job by ID"""
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM email_jobs WHERE id = ?",
                (job_id,)
            ).fetchone()

            if row:
                data = dict(row)
                data['to'] = data.pop('to_recipients')
                return EmailJob.from_dict(data)
            return None

    def update(self, job: EmailJob) -> bool:
        """Update job"""
        data = job.to_dict()

        with self.db.connection() as conn:
            cursor = conn.execute("""
                UPDATE email_jobs SET
                    to_recipients = :to, cc = :cc, bcc = :bcc,
                    subject = :subject, html = :html, text = :text,
                    from_email = :from_email, from_name = :from_name,
                    reply_to = :reply_to, template = :template,
                    template_data = :template_data, attachments = :attachments,
                    track_clicks = :track_clicks, track_opens = :track_opens,
                    client_reference = :client_reference, priority = :priority,
                    status = :status, retries = :retries, max_retries = :max_retries,
                    scheduled_at = :scheduled_at, started_at = :started_at,
                    completed_at = :completed_at, result = :result, error = :error,
                    request_id = :request_id, tags = :tags, metadata = :metadata,
                    batch_id = :batch_id
                WHERE id = :id
            """, data)
            conn.commit()
            return cursor.rowcount > 0

    def delete(self, job_id: str) -> bool:
        """Delete job"""
        with self.db.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM email_jobs WHERE id = ?",
                (job_id,)
            )
            conn.commit()
            return cursor.rowcount > 0

    def get_next_pending(self) -> Optional[EmailJob]:
        """
        Get next job ready for processing
        Ordered by priority (lower first), then created_at
        """
        now = datetime.utcnow().isoformat()

        with self.db.connection() as conn:
            row = conn.execute("""
                SELECT * FROM email_jobs
                WHERE status IN ('pending', 'scheduled')
                AND (scheduled_at IS NULL OR scheduled_at <= ?)
                ORDER BY priority ASC, created_at ASC
                LIMIT 1
            """, (now,)).fetchone()

            if row:
                data = dict(row)
                data['to'] = data.pop('to_recipients')
                return EmailJob.from_dict(data)
            return None

    def get_by_status(
        self,
        status: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[EmailJob]:
        """Get jobs by status"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT * FROM email_jobs
                WHERE status = ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (status, limit, offset)).fetchall()

            jobs = []
            for row in rows:
                data = dict(row)
                data['to'] = data.pop('to_recipients')
                jobs.append(EmailJob.from_dict(data))
            return jobs

    def get_by_batch(self, batch_id: str) -> List[EmailJob]:
        """Get all jobs in a batch"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT * FROM email_jobs
                WHERE batch_id = ?
                ORDER BY created_at ASC
            """, (batch_id,)).fetchall()

            jobs = []
            for row in rows:
                data = dict(row)
                data['to'] = data.pop('to_recipients')
                jobs.append(EmailJob.from_dict(data))
            return jobs

    def count_by_status(self) -> Dict[str, int]:
        """Count jobs by status"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT status, COUNT(*) as count
                FROM email_jobs
                GROUP BY status
            """).fetchall()

            return {row['status']: row['count'] for row in rows}

    def get_statistics(self) -> Dict[str, Any]:
        """Get comprehensive statistics"""
        with self.db.connection() as conn:
            # Overall counts
            status_counts = self.count_by_status()

            # Today's counts
            today = datetime.utcnow().date().isoformat()
            today_row = conn.execute("""
                SELECT COUNT(*) as count FROM email_jobs
                WHERE DATE(created_at) = ?
            """, (today,)).fetchone()

            # Recent performance
            recent_completed = conn.execute("""
                SELECT COUNT(*) as count FROM email_jobs
                WHERE status = 'completed'
                AND completed_at >= datetime('now', '-1 hour')
            """).fetchone()

            return {
                "by_status": status_counts,
                "total_jobs": sum(status_counts.values()),
                "today_created": today_row['count'] if today_row else 0,
                "last_hour_completed": recent_completed['count'] if recent_completed else 0
            }

    def cleanup_old_jobs(self, days: int = 30) -> int:
        """Delete completed/failed jobs older than N days"""
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        with self.db.connection() as conn:
            cursor = conn.execute("""
                DELETE FROM email_jobs
                WHERE status IN ('completed', 'failed', 'cancelled')
                AND created_at < ?
            """, (cutoff,))
            conn.commit()
            return cursor.rowcount


class EventRepository:
    """Email Event Repository"""

    def __init__(self, db: Database):
        self.db = db

    def create(self, event: EmailEvent) -> EmailEvent:
        """Create event"""
        data = event.to_dict()

        with self.db.connection() as conn:
            conn.execute("""
                INSERT INTO email_events (id, job_id, event_type, timestamp, recipient, metadata)
                VALUES (:id, :job_id, :event_type, :timestamp, :recipient, :metadata)
            """, data)
            conn.commit()

        return event

    def get_by_job(self, job_id: str) -> List[EmailEvent]:
        """Get all events for a job"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT * FROM email_events
                WHERE job_id = ?
                ORDER BY timestamp ASC
            """, (job_id,)).fetchall()

            return [EmailEvent.from_dict(dict(row)) for row in rows]


class RateLimiter:
    """
    Token Bucket Rate Limiter
    Prevents exceeding email sending limits
    """

    def __init__(self, db: Database):
        self.db = db

    def check_limit(self, window: str, limit: int, window_seconds: int) -> bool:
        """
        Check if rate limit allows operation

        Args:
            window: Rate limit window key (e.g., 'minute', 'hour')
            limit: Max operations allowed in window
            window_seconds: Window duration in seconds

        Returns:
            True if operation allowed, False if rate limited
        """
        now = datetime.utcnow()
        window_key = f"{window}:{now.strftime('%Y%m%d%H%M') if window == 'minute' else now.strftime('%Y%m%d%H')}"

        with self.db.connection() as conn:
            row = conn.execute("""
                SELECT count, window_start FROM rate_limits
                WHERE window_key = ?
            """, (window_key,)).fetchone()

            if row:
                window_start = datetime.fromisoformat(row['window_start'])
                if (now - window_start).total_seconds() > window_seconds:
                    # Window expired, reset
                    conn.execute("""
                        UPDATE rate_limits
                        SET count = 1, window_start = ?
                        WHERE window_key = ?
                    """, (now.isoformat(), window_key))
                    conn.commit()
                    return True
                elif row['count'] < limit:
                    # Increment counter
                    conn.execute("""
                        UPDATE rate_limits
                        SET count = count + 1
                        WHERE window_key = ?
                    """, (window_key,))
                    conn.commit()
                    return True
                else:
                    # Rate limited
                    return False
            else:
                # New window
                conn.execute("""
                    INSERT INTO rate_limits (window_key, count, window_start)
                    VALUES (?, 1, ?)
                """, (window_key, now.isoformat()))
                conn.commit()
                return True

    def is_allowed(self) -> bool:
        """Check all rate limits"""
        if not settings.rate_limit_enabled:
            return True

        checks = [
            ('second', settings.rate_limit_per_second, 1),
            ('minute', settings.rate_limit_per_minute, 60),
            ('hour', settings.rate_limit_per_hour, 3600),
        ]

        for window, limit, seconds in checks:
            if not self.check_limit(window, limit, seconds):
                logger.warning(f"Rate limited: {window} limit ({limit}) exceeded")
                return False

        return True


# Global database instance
_db: Optional[Database] = None


def get_database() -> Database:
    """Get global database instance"""
    global _db
    if _db is None:
        _db = Database()
    return _db


def get_job_repository() -> JobRepository:
    """Get job repository"""
    return JobRepository(get_database())


def get_event_repository() -> EventRepository:
    """Get event repository"""
    return EventRepository(get_database())


def get_rate_limiter() -> RateLimiter:
    """Get rate limiter"""
    return RateLimiter(get_database())
