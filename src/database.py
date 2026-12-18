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
from typing import Any, TypeVar
from enum import Enum
from pathlib import Path
import logging

from .config import settings
from .exceptions import IdempotencyConflictError
from .template_artifacts import (
    TemplateArtifact,
    TemplateArtifactError,
    validate_template_artifact_reference,
)
from .time_utils import is_due, parse_datetime, utc_iso, utc_now

logger = logging.getLogger(__name__)

# Type variable for generic repository
T = TypeVar('T')


class JobStatus(Enum):
    """Email job lifecycle states"""
    PENDING = "pending"
    SCHEDULED = "scheduled"
    PROCESSING = "processing"
    SUBMITTED = "submitted"
    # Legacy v2 terminal value retained so old rows remain readable.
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
    to: list[str] = field(default_factory=list)
    cc: list[str] | None = None
    bcc: list[str] | None = None

    # Content
    subject: str = ""
    html: str = ""
    text: str | None = None

    # Sender override
    from_email: str | None = None
    from_name: str | None = None
    reply_to: str | None = None

    # Template support
    template: str | None = None
    template_data: dict | None = None
    # Immutable compiled-template provenance.  Legacy template fields remain
    # readable, but a published artifact reference is the stronger identity.
    template_artifact_id: str | None = None
    template_artifact_revision: int | None = None
    template_artifact_sha256: str | None = None

    # Attachments
    attachments: list[dict] | None = None

    # Tracking
    track_clicks: bool = True
    track_opens: bool = True
    client_reference: str | None = None

    # Job control
    priority: int = JobPriority.NORMAL.value
    status: str = JobStatus.PENDING.value
    retries: int = 0
    max_retries: int = 3

    # Timestamps
    created_at: str = field(default_factory=utc_iso)
    scheduled_at: str | None = None
    started_at: str | None = None
    submitted_at: str | None = None
    completed_at: str | None = None

    # Worker lease fields prevent two workers from sending the same job.
    worker_id: str | None = None
    lease_until: str | None = None

    # Results
    result: dict | None = None
    error: str | None = None
    request_id: str | None = None

    # Metadata
    tags: list[str] | None = None
    metadata: dict | None = None
    batch_id: str | None = None

    def __post_init__(self):
        """Enforce immutable artifact provenance at the persistence entity boundary."""

        validate_template_artifact_reference(
            self.template_artifact_id,
            self.template_artifact_revision,
            self.template_artifact_sha256,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary"""
        data = asdict(self)
        # Convert lists/dicts to JSON strings for storage
        for key in ['to', 'cc', 'bcc', 'attachments', 'template_data', 'result', 'tags', 'metadata']:
            if data.get(key) is not None:
                data[key] = json.dumps(data[key])
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmailJob:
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
        return is_due(self.scheduled_at)


@dataclass
class EmailEvent:
    """
    Email Event Entity
    Tracks delivery events (sent, delivered, opened, clicked, bounced)
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    job_id: str = ""
    event_type: str = ""  # sent, delivered, opened, clicked, bounced, complained
    timestamp: str = field(default_factory=utc_iso)
    recipient: str | None = None
    metadata: dict | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if data.get('metadata'):
            data['metadata'] = json.dumps(data['metadata'])
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmailEvent:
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
        template_artifact_id TEXT,
        template_artifact_revision INTEGER,
        template_artifact_sha256 TEXT,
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
        submitted_at TEXT,
        completed_at TEXT,
        result TEXT,
        error TEXT,
        request_id TEXT,
        tags TEXT,
        metadata TEXT,
        batch_id TEXT,
        worker_id TEXT,
        lease_until TEXT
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

    -- Webhook receipt ledger for idempotent event processing
    CREATE TABLE IF NOT EXISTS webhook_receipts (
        event_id TEXT PRIMARY KEY,
        received_at TEXT NOT NULL,
        event_type TEXT NOT NULL,
        recipient TEXT
    );

    -- Suppression list used by the worker before delivery
    CREATE TABLE IF NOT EXISTS email_suppressions (
        email TEXT PRIMARY KEY,
        reason TEXT NOT NULL,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    -- Caller Idempotency-Key deduplication ledger (v3.1)
    CREATE TABLE IF NOT EXISTS idempotency_keys (
        key TEXT PRIMARY KEY,
        request_sha256 TEXT NOT NULL,
        job_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_idempotency_expires ON idempotency_keys(expires_at);

    -- Durable webhook callback outbox with retry and dead-letter states (v3.1)
    CREATE TABLE IF NOT EXISTS webhook_outbox (
        event_id TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,
        recipient TEXT,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER DEFAULT 0,
        max_attempts INTEGER DEFAULT 5,
        next_attempt_at TEXT,
        last_error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT
    );

    CREATE INDEX IF NOT EXISTS idx_webhook_outbox_due ON webhook_outbox(status, next_attempt_at);

    -- Immutable compiled Template Artifact v1 registry (v3.2)
    CREATE TABLE IF NOT EXISTS template_artifacts (
        artifact_id TEXT NOT NULL,
        revision INTEGER NOT NULL,
        content_sha256 TEXT NOT NULL,
        schema_version TEXT NOT NULL,
        source_format TEXT NOT NULL,
        renderer TEXT NOT NULL,
        artifact_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'published',
        created_at TEXT NOT NULL,
        PRIMARY KEY (artifact_id, revision)
    );

    CREATE INDEX IF NOT EXISTS idx_artifacts_sha256 ON template_artifacts(content_sha256);
    """

    CURRENT_SCHEMA_VERSION = 4

    def __init__(self, db_path: str = None):
        """
        Initialize database

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path or settings.database_url.replace('sqlite:///', '')
        db_parent = Path(self.db_path).expanduser().resolve().parent
        db_parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_db()
        logger.info(f"BOB Database initialized: {self.db_path}")

    def _init_db(self):
        """Initialize database schema and apply ordered forward migrations."""
        with self.connection() as conn:
            conn.executescript(self.SCHEMA)
            self._ensure_columns(conn)
            self._apply_migrations(conn)
            conn.commit()

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        """Apply ordered, idempotent SQLite migrations tracked via PRAGMA user_version."""
        current = int(conn.execute("PRAGMA user_version").fetchone()[0])

        # v1 -> v2: Ensure immutable job-level artifact trigger and lease index
        if current < 2:
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_template_artifact_rewrite
                BEFORE UPDATE OF
                    template_artifact_id,
                    template_artifact_revision,
                    template_artifact_sha256
                ON email_jobs
                WHEN OLD.template_artifact_id IS NOT NEW.template_artifact_id
                  OR OLD.template_artifact_revision IS NOT NEW.template_artifact_revision
                  OR OLD.template_artifact_sha256 IS NOT NEW.template_artifact_sha256
                BEGIN
                    SELECT RAISE(ABORT, 'template artifact provenance is immutable');
                END
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_lease ON email_jobs(lease_until)")
            conn.execute("PRAGMA user_version = 2")
            current = 2

        # v2 -> v3: Ensure idempotency_keys and webhook_outbox indexes exist
        if current < 3:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_idempotency_expires ON idempotency_keys(expires_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_webhook_outbox_due ON webhook_outbox(status, next_attempt_at)"
            )
            conn.execute("PRAGMA user_version = 3")
            current = 3

        # v3 -> v4: Protect published template_artifacts rows against mutation
        if current < 4:
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_published_artifact_mutation
                BEFORE UPDATE OF content_sha256, artifact_json, schema_version
                ON template_artifacts
                WHEN OLD.content_sha256 IS NOT NEW.content_sha256
                  OR OLD.artifact_json IS NOT NEW.artifact_json
                  OR OLD.schema_version IS NOT NEW.schema_version
                BEGIN
                    SELECT RAISE(ABORT, 'published template artifact content is immutable');
                END
                """
            )
            conn.execute("PRAGMA user_version = 4")

    def schema_version(self) -> int:
        """Return the current SQLite PRAGMA user_version."""
        with self.connection() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    @staticmethod
    def _ensure_columns(conn: sqlite3.Connection):
        """Add v3 columns when opening a database created by v2."""

        existing = {
            row['name']
            for row in conn.execute("PRAGMA table_info(email_jobs)").fetchall()
        }
        for name, definition in (
            ('worker_id', 'TEXT'),
            ('lease_until', 'TEXT'),
            ('submitted_at', 'TEXT'),
            ('template_artifact_id', 'TEXT'),
            ('template_artifact_revision', 'INTEGER'),
            ('template_artifact_sha256', 'TEXT'),
        ):
            if name not in existing:
                conn.execute(f"ALTER TABLE email_jobs ADD COLUMN {name} {definition}")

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
            self._local.connection.execute("PRAGMA foreign_keys = ON")
            self._local.connection.execute("PRAGMA busy_timeout = 30000")
            # Enable WAL mode for better concurrency
            self._local.connection.execute("PRAGMA journal_mode=WAL")
            self._local.connection.execute("PRAGMA synchronous=NORMAL")

        try:
            yield self._local.connection
        except Exception:
            self._local.connection.rollback()
            raise

    def backup(self, destination: str) -> dict[str, Any]:
        """Create a consistent hot SQLite backup using the Online Backup API."""
        dest_path = Path(destination).expanduser().resolve()
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as source_conn:
            dest_conn = sqlite3.connect(str(dest_path))
            try:
                source_conn.backup(dest_conn)
            finally:
                dest_conn.close()
        size_bytes = dest_path.stat().st_size if dest_path.exists() else 0
        return {
            "source": self.db_path,
            "destination": str(dest_path),
            "size_bytes": size_bytes,
            "backed_up_at": utc_iso(),
        }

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
                    template_artifact_id, template_artifact_revision, template_artifact_sha256,
                    attachments, track_clicks, track_opens, client_reference,
                    priority, status, retries, max_retries, created_at,
                    scheduled_at, started_at, submitted_at, completed_at, result, error,
                    request_id, tags, metadata, batch_id
                    , worker_id, lease_until
                ) VALUES (
                    :id, :to, :cc, :bcc, :subject, :html, :text,
                    :from_email, :from_name, :reply_to, :template, :template_data,
                    :template_artifact_id, :template_artifact_revision, :template_artifact_sha256,
                    :attachments, :track_clicks, :track_opens, :client_reference,
                    :priority, :status, :retries, :max_retries, :created_at,
                    :scheduled_at, :started_at, :submitted_at, :completed_at, :result, :error,
                    :request_id, :tags, :metadata, :batch_id,
                    :worker_id, :lease_until
                )
            """, data)
            conn.commit()

        logger.debug(f"Created job {job.id[:8]}")
        return job

    def create_idempotent(
        self,
        job: EmailJob,
        idempotency_key: str,
        request_sha256: str,
        ttl_seconds: int = 86400,
    ) -> tuple[EmailJob, bool]:
        """Atomically create a job or return the existing job for the same key.

        Returns ``(job, replayed)``. Raises ``IdempotencyConflictError`` if the
        same key was previously used with a different request fingerprint.
        """
        now = utc_now()
        now_iso = utc_iso(now)
        expires_iso = utc_iso(now + timedelta(seconds=max(60, ttl_seconds)))
        data = job.to_dict()

        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM idempotency_keys WHERE key = ? AND expires_at < ?",
                (idempotency_key, now_iso),
            )
            existing = conn.execute(
                "SELECT request_sha256, job_id FROM idempotency_keys WHERE key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                if existing["request_sha256"] != request_sha256:
                    conn.rollback()
                    raise IdempotencyConflictError(idempotency_key)
                row = conn.execute(
                    "SELECT * FROM email_jobs WHERE id = ?",
                    (existing["job_id"],),
                ).fetchone()
                conn.commit()
                if row is not None:
                    job_data = dict(row)
                    job_data["to"] = job_data.pop("to_recipients")
                    return EmailJob.from_dict(job_data), True
                # Original job was cleaned up; re-bind cleanly below.
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("DELETE FROM idempotency_keys WHERE key = ?", (idempotency_key,))

            conn.execute("""
                INSERT INTO email_jobs (
                    id, to_recipients, cc, bcc, subject, html, text,
                    from_email, from_name, reply_to, template, template_data,
                    template_artifact_id, template_artifact_revision, template_artifact_sha256,
                    attachments, track_clicks, track_opens, client_reference,
                    priority, status, retries, max_retries, created_at,
                    scheduled_at, started_at, submitted_at, completed_at, result, error,
                    request_id, tags, metadata, batch_id,
                    worker_id, lease_until
                ) VALUES (
                    :id, :to, :cc, :bcc, :subject, :html, :text,
                    :from_email, :from_name, :reply_to, :template, :template_data,
                    :template_artifact_id, :template_artifact_revision, :template_artifact_sha256,
                    :attachments, :track_clicks, :track_opens, :client_reference,
                    :priority, :status, :retries, :max_retries, :created_at,
                    :scheduled_at, :started_at, :submitted_at, :completed_at, :result, :error,
                    :request_id, :tags, :metadata, :batch_id,
                    :worker_id, :lease_until
                )
            """, data)
            conn.execute("""
                INSERT INTO idempotency_keys (key, request_sha256, job_id, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
            """, (idempotency_key, request_sha256, job.id, now_iso, expires_iso))
            conn.commit()
            return job, False

    def get(self, job_id: str) -> EmailJob | None:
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
            existing = conn.execute(
                """
                SELECT template_artifact_id,
                       template_artifact_revision,
                       template_artifact_sha256
                FROM email_jobs
                WHERE id = ?
                """,
                (job.id,),
            ).fetchone()
            if existing is not None:
                current_reference = (
                    job.template_artifact_id,
                    job.template_artifact_revision,
                    job.template_artifact_sha256,
                )
                stored_reference = tuple(existing)
                if current_reference != stored_reference:
                    raise TemplateArtifactError(
                        "template artifact provenance is immutable once queued"
                    )

            cursor = conn.execute("""
                UPDATE email_jobs SET
                    to_recipients = :to, cc = :cc, bcc = :bcc,
                    subject = :subject, html = :html, text = :text,
                    from_email = :from_email, from_name = :from_name,
                    reply_to = :reply_to, template = :template,
                    template_data = :template_data, attachments = :attachments,
                    template_artifact_id = :template_artifact_id,
                    template_artifact_revision = :template_artifact_revision,
                    template_artifact_sha256 = :template_artifact_sha256,
                    track_clicks = :track_clicks, track_opens = :track_opens,
                    client_reference = :client_reference, priority = :priority,
                    status = :status, retries = :retries, max_retries = :max_retries,
                    scheduled_at = :scheduled_at, started_at = :started_at,
                    submitted_at = :submitted_at,
                    completed_at = :completed_at, result = :result, error = :error,
                    request_id = :request_id, tags = :tags, metadata = :metadata,
                    batch_id = :batch_id, worker_id = :worker_id,
                    lease_until = :lease_until
                WHERE id = :id
            """, data)
            conn.commit()
            return cursor.rowcount > 0

    def count_active(self) -> int:
        """Count jobs occupying queue capacity."""

        with self.db.connection() as conn:
            row = conn.execute("""
                SELECT COUNT(*) AS count FROM email_jobs
                WHERE status IN ('pending', 'scheduled', 'processing', 'retrying')
            """).fetchone()
            return int(row['count']) if row else 0

    def has_ready(self) -> bool:
        """Return whether at least one due job is available."""

        now = utc_iso()
        with self.db.connection() as conn:
            row = conn.execute("""
                SELECT 1 FROM email_jobs
                WHERE status IN ('pending', 'scheduled')
                AND (scheduled_at IS NULL OR scheduled_at <= ?)
                LIMIT 1
            """, (now,)).fetchone()
            return row is not None

    def claim_next_pending(
        self,
        worker_id: str,
        lease_seconds: int = 300
    ) -> EmailJob | None:
        """Atomically claim the next due job for one worker.

        The previous implementation selected a job and updated it in separate
        statements.  Two workers could therefore send the same email.  The
        immediate transaction below serializes the claim itself while keeping
        the actual provider call outside the transaction.
        """

        now = utc_now()
        now_iso = utc_iso(now)
        lease_iso = utc_iso(now + timedelta(seconds=max(1, lease_seconds)))

        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("""
                SELECT * FROM email_jobs
                WHERE status IN ('pending', 'scheduled')
                AND (scheduled_at IS NULL OR scheduled_at <= ?)
                ORDER BY priority ASC, created_at ASC
                LIMIT 1
            """, (now_iso,)).fetchone()

            if not row:
                conn.commit()
                return None

            cursor = conn.execute("""
                UPDATE email_jobs
                SET status = 'processing', started_at = ?,
                    worker_id = ?, lease_until = ?
                WHERE id = ? AND status IN ('pending', 'scheduled')
            """, (now_iso, worker_id, lease_iso, row['id']))

            if cursor.rowcount != 1:
                conn.rollback()
                return None

            data = dict(row)
            data['to'] = data.pop('to_recipients')
            data['status'] = JobStatus.PROCESSING.value
            data['started_at'] = now_iso
            data['worker_id'] = worker_id
            data['lease_until'] = lease_iso
            conn.commit()
            return EmailJob.from_dict(data)

    def recover_stale_jobs(
        self,
        stale_before: datetime | None = None,
        lease_cutoff: datetime | None = None,
    ) -> int:
        """Return expired processing jobs to the pending state.

        Leased jobs expire when ``lease_until < lease_cutoff`` (defaults to
        ``stale_before`` if explicitly passed for backward compatibility, or
        ``utc_now()`` when called without arguments). Legacy jobs without a
        lease expire when ``started_at < stale_before``.
        """

        now = utc_now()
        started_dt = stale_before if stale_before is not None else now - timedelta(
            seconds=settings.worker_lease_seconds
        )
        lease_dt = lease_cutoff if lease_cutoff is not None else (
            stale_before if stale_before is not None else now
        )
        started_cut = utc_iso(started_dt)
        lease_cut = utc_iso(lease_dt)
        with self.db.connection() as conn:
            cursor = conn.execute("""
                UPDATE email_jobs
                SET status = 'pending', started_at = NULL,
                    worker_id = NULL, lease_until = NULL
                WHERE status = 'processing'
                AND (
                    (lease_until IS NOT NULL AND lease_until < ?)
                    OR (lease_until IS NULL AND started_at < ?)
                )
            """, (lease_cut, started_cut))
            conn.commit()
            return cursor.rowcount

    def release_claim(self, job_id: str, worker_id: str) -> bool:
        """Return a just-claimed job to pending when admission is rejected."""

        with self.db.connection() as conn:
            cursor = conn.execute("""
                UPDATE email_jobs
                SET status = 'pending', started_at = NULL,
                    worker_id = NULL, lease_until = NULL
                WHERE id = ? AND status = 'processing' AND worker_id = ?
            """, (job_id, worker_id))
            conn.commit()
            return cursor.rowcount == 1

    def delete(self, job_id: str) -> bool:
        """Delete job"""
        with self.db.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM email_jobs WHERE id = ?",
                (job_id,)
            )
            conn.commit()
            return cursor.rowcount > 0

    def get_next_pending(self) -> EmailJob | None:
        """
        Get next job ready for processing
        Ordered by priority (lower first), then created_at
        """
        now = utc_iso()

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

    def get_all(self, limit: int = 100, offset: int = 0) -> list[EmailJob]:
        """Get jobs across all statuses ordered by creation time descending."""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT * FROM email_jobs
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()

            jobs = []
            for row in rows:
                data = dict(row)
                data['to'] = data.pop('to_recipients')
                jobs.append(EmailJob.from_dict(data))
            return jobs

    def get_by_status(
        self,
        status: str,
        limit: int = 100,
        offset: int = 0
    ) -> list[EmailJob]:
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

    def get_by_batch(self, batch_id: str) -> list[EmailJob]:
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

    def count_by_status(self) -> dict[str, int]:
        """Count jobs by status"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT status, COUNT(*) as count
                FROM email_jobs
                GROUP BY status
            """).fetchall()

            return {row['status']: row['count'] for row in rows}

    def get_statistics(self) -> dict[str, Any]:
        """Get comprehensive statistics"""
        with self.db.connection() as conn:
            # Overall counts
            status_counts = self.count_by_status()

            # Today's counts
            today = utc_now().date().isoformat()
            today_row = conn.execute("""
                SELECT COUNT(*) as count FROM email_jobs
                WHERE DATE(created_at) = ?
            """, (today,)).fetchone()

            # Recent performance (use ISO UTC cutoff to match stored UTC format)
            one_hour_ago = utc_iso(utc_now() - timedelta(hours=1))
            recent_completed = conn.execute("""
                SELECT COUNT(*) as count FROM email_jobs
                WHERE status IN ('submitted', 'completed')
                AND completed_at >= ?
            """, (one_hour_ago,)).fetchone()

            return {
                "by_status": status_counts,
                "total_jobs": sum(status_counts.values()),
                "today_created": today_row['count'] if today_row else 0,
                "last_hour_completed": recent_completed['count'] if recent_completed else 0
            }

    def cleanup_old_jobs(self, days: int = 30) -> int:
        """Delete completed/failed/cancelled jobs older than N days.

        Removes child email_events first so PRAGMA foreign_keys = ON never
        raises IntegrityError, and prunes expired rate-limit buckets.
        """
        cutoff = utc_iso(utc_now() - timedelta(days=days))
        rate_limit_cutoff = utc_iso(utc_now() - timedelta(days=2))

        with self.db.connection() as conn:
            conn.execute("""
                DELETE FROM email_events
                WHERE job_id IN (
                    SELECT id FROM email_jobs
                    WHERE status IN ('submitted', 'completed', 'failed', 'cancelled')
                    AND created_at < ?
                )
            """, (cutoff,))
            cursor = conn.execute("""
                DELETE FROM email_jobs
                WHERE status IN ('submitted', 'completed', 'failed', 'cancelled')
                AND created_at < ?
            """, (cutoff,))
            conn.execute(
                "DELETE FROM rate_limits WHERE window_start < ?",
                (rate_limit_cutoff,),
            )
            conn.execute(
                "DELETE FROM idempotency_keys WHERE expires_at < ?",
                (utc_iso(),),
            )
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

    def get_by_job(self, job_id: str) -> list[EmailEvent]:
        """Get all events for a job"""
        with self.db.connection() as conn:
            rows = conn.execute("""
                SELECT * FROM email_events
                WHERE job_id = ?
                ORDER BY timestamp ASC
            """, (job_id,)).fetchall()

            return [EmailEvent.from_dict(dict(row)) for row in rows]


class TemplateArtifactRepository:
    """Immutable persistence registry for compiled Template Artifact v1 revisions."""

    def __init__(self, db: Database):
        self.db = db

    def publish(self, artifact: TemplateArtifact) -> TemplateArtifact:
        """Persist an immutable artifact revision.

        Publishing the exact same `(artifact_id, revision, content_sha256)` is
        idempotent; publishing different content under an existing revision
        raises ``TemplateArtifactError``.
        """
        serialized = artifact.to_json()
        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                """
                SELECT content_sha256, artifact_json
                FROM template_artifacts
                WHERE artifact_id = ? AND revision = ?
                """,
                (artifact.artifact_id, artifact.revision),
            ).fetchone()
            if existing is not None:
                if existing["content_sha256"] != artifact.content_sha256:
                    conn.rollback()
                    raise TemplateArtifactError(
                        f"artifact '{artifact.artifact_id}' revision {artifact.revision} "
                        "is already published with different content"
                    )
                conn.commit()
                return TemplateArtifact.from_json(existing["artifact_json"])

            conn.execute(
                """
                INSERT INTO template_artifacts (
                    artifact_id, revision, content_sha256, schema_version,
                    source_format, renderer, artifact_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'published', ?)
                """,
                (
                    artifact.artifact_id,
                    artifact.revision,
                    artifact.content_sha256,
                    artifact.schema_version,
                    artifact.source_format,
                    artifact.renderer,
                    serialized,
                    utc_iso(artifact.created_at),
                ),
            )
            conn.commit()
            return artifact

    def get(self, artifact_id: str, revision: int | None = None) -> TemplateArtifact | None:
        """Retrieve a specific revision or the latest published revision."""
        with self.db.connection() as conn:
            if revision is not None:
                row = conn.execute(
                    """
                    SELECT artifact_json FROM template_artifacts
                    WHERE artifact_id = ? AND revision = ?
                    """,
                    (artifact_id, revision),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT artifact_json FROM template_artifacts
                    WHERE artifact_id = ?
                    ORDER BY revision DESC
                    LIMIT 1
                    """,
                    (artifact_id,),
                ).fetchone()
            return TemplateArtifact.from_json(row["artifact_json"]) if row else None

    def list_artifacts(self, limit: int = 100) -> list[dict[str, Any]]:
        """List published artifact revisions ordered newest first."""
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT artifact_id, revision, content_sha256, schema_version,
                       source_format, renderer, status, created_at
                FROM template_artifacts
                ORDER BY artifact_id ASC, revision DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]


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
        if limit <= 0:
            return False

        window_sizes = {
            'second': 1,
            'minute': 60,
            'hour': 3600,
            'day': 86400,
        }
        if window not in window_sizes:
            raise ValueError(f"Unknown rate-limit window: {window}")

        now = utc_now()
        window_seconds = window_sizes[window]
        bucket = int(now.timestamp()) // window_seconds
        window_key = f"{window}:{bucket}"
        bucket_start = datetime.fromtimestamp(bucket * window_seconds, tz=now.tzinfo)

        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("""
                SELECT count, window_start FROM rate_limits
                WHERE window_key = ?
            """, (window_key,)).fetchone()

            if row:
                window_start = parse_datetime(row['window_start'])
                if window_start is None or (now - window_start).total_seconds() >= window_seconds:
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
                    conn.rollback()
                    return False
            else:
                # New window
                conn.execute("""
                    INSERT INTO rate_limits (window_key, count, window_start)
                    VALUES (?, 1, ?)
                """, (window_key, utc_iso(bucket_start)))
                conn.commit()
                return True

    def is_allowed(self) -> bool:
        """Atomically reserve one token across every configured time window."""
        if not settings.rate_limit_enabled:
            return True

        checks = [
            ('second', settings.rate_limit_per_second, 1),
            ('minute', settings.rate_limit_per_minute, 60),
            ('hour', settings.rate_limit_per_hour, 3600),
            ('day', settings.rate_limit_per_day, 86400),
        ]

        if any(limit <= 0 for _, limit, _ in checks):
            return False

        now = utc_now()
        buckets = [
            (
                window,
                limit,
                seconds,
                f"{window}:{int(now.timestamp()) // seconds}",
            )
            for window, limit, seconds in checks
        ]

        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = {
                item[0]: conn.execute(
                    "SELECT count, window_start FROM rate_limits WHERE window_key = ?",
                    (item[3],),
                ).fetchone()
                for item in buckets
            }

            for window, limit, seconds, _window_key in buckets:
                row = rows[window]
                if not row:
                    continue
                window_start = parse_datetime(row['window_start'])
                if (
                    window_start is not None
                    and (now - window_start).total_seconds() < seconds
                    and row['count'] >= limit
                ):
                    conn.rollback()
                    logger.warning("Rate limited: %s limit (%s) exceeded", window, limit)
                    return False

            for window, _, seconds, window_key in buckets:
                row = rows[window]
                if row:
                    window_start = parse_datetime(row['window_start'])
                    if window_start is None or (now - window_start).total_seconds() >= seconds:
                        conn.execute(
                            "UPDATE rate_limits SET count = 1, window_start = ? WHERE window_key = ?",
                            (utc_iso(now), window_key),
                        )
                    else:
                        conn.execute(
                            "UPDATE rate_limits SET count = count + 1 WHERE window_key = ?",
                            (window_key,),
                        )
                else:
                    conn.execute(
                        "INSERT INTO rate_limits (window_key, count, window_start) VALUES (?, 1, ?)",
                        (window_key, utc_iso(now)),
                    )
            conn.commit()
            return True

    def peek(self, window: str, limit: int) -> bool:
        """Check a window without consuming a token (used by health checks)."""

        if not settings.rate_limit_enabled:
            return True
        if limit <= 0:
            return False
        window_sizes = {'second': 1, 'minute': 60, 'hour': 3600, 'day': 86400}
        if window not in window_sizes:
            raise ValueError(f"Unknown rate-limit window: {window}")
        seconds = window_sizes[window]
        bucket = int(utc_now().timestamp()) // seconds
        window_key = f"{window}:{bucket}"
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT count FROM rate_limits WHERE window_key = ?",
                (window_key,)
            ).fetchone()
            return not row or row['count'] < limit


# Global database instance
_db: Database | None = None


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


def get_artifact_repository() -> TemplateArtifactRepository:
    """Get immutable template artifact repository"""
    return TemplateArtifactRepository(get_database())


def get_rate_limiter() -> RateLimiter:
    """Get rate limiter"""
    return RateLimiter(get_database())
