"""
BOB Mailer - Audit Logging System
Break Ordinary Boundaries

Comprehensive audit trail for all operations:
- All email sends
- Queue operations
- Campaign changes
- Configuration changes
- Authentication events
- Error tracking
"""

import json
import sqlite3
import logging
import threading
from datetime import timedelta
from typing import Any
from dataclasses import dataclass
from enum import Enum
from contextlib import contextmanager

from .config import settings
from .time_utils import utc_iso, utc_now

logger = logging.getLogger(__name__)


class AuditAction(Enum):
    """Audit action types"""
    # Email operations
    EMAIL_SENT = "email.sent"
    EMAIL_FAILED = "email.failed"
    EMAIL_QUEUED = "email.queued"
    EMAIL_DELIVERED = "email.delivered"
    EMAIL_OPENED = "email.opened"
    EMAIL_CLICKED = "email.clicked"
    EMAIL_BOUNCED = "email.bounced"

    # Queue operations
    QUEUE_ENQUEUE = "queue.enqueue"
    QUEUE_DEQUEUE = "queue.dequeue"
    QUEUE_COMPLETE = "queue.complete"
    QUEUE_FAIL = "queue.fail"
    QUEUE_CANCEL = "queue.cancel"
    QUEUE_CLEANUP = "queue.cleanup"

    # Campaign operations
    CAMPAIGN_CREATED = "campaign.created"
    CAMPAIGN_UPDATED = "campaign.updated"
    CAMPAIGN_STARTED = "campaign.started"
    CAMPAIGN_PAUSED = "campaign.paused"
    CAMPAIGN_RESUMED = "campaign.resumed"
    CAMPAIGN_COMPLETED = "campaign.completed"
    CAMPAIGN_CANCELLED = "campaign.cancelled"
    CAMPAIGN_DELETED = "campaign.deleted"

    # System operations
    SYSTEM_START = "system.start"
    SYSTEM_STOP = "system.stop"
    SYSTEM_ERROR = "system.error"
    SYSTEM_HEALTH_CHECK = "system.health_check"

    # Worker operations
    WORKER_START = "worker.start"
    WORKER_STOP = "worker.stop"
    WORKER_ERROR = "worker.error"

    # API operations
    API_REQUEST = "api.request"
    API_ERROR = "api.error"

    # Scheduler operations
    SCHEDULER_TASK = "scheduler.task"
    SCHEDULER_ERROR = "scheduler.error"


class AuditSeverity(Enum):
    """Audit severity levels"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class AuditEntry:
    """An audit log entry"""
    id: str
    timestamp: str
    action: AuditAction
    severity: AuditSeverity
    component: str
    message: str
    details: dict[str, Any]
    user_id: str | None = None
    ip_address: str | None = None
    request_id: str | None = None
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "action": self.action.value,
            "severity": self.severity.value,
            "component": self.component,
            "message": self.message,
            "details": self.details,
            "user_id": self.user_id,
            "ip_address": self.ip_address,
            "request_id": self.request_id,
            "duration_ms": self.duration_ms
        }


def derive_audit_db_path(main_db_path: str) -> str:
    """Derive a colocated SQLite audit database path from a main database path."""
    raw_path = main_db_path.replace('sqlite:///', '')
    if raw_path == ":memory:":
        return ":memory:"
    from pathlib import Path
    base = Path(raw_path)
    suffix = base.suffix or ".db"
    return str(base.with_name(f"{base.stem}_audit{suffix}"))


class AuditLogger:
    """
    BOB Mailer Audit Logger
    Break Ordinary Boundaries

    Comprehensive audit trail with:
    - SQLite persistence
    - Structured logging
    - Query capabilities
    - Retention policies
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS audit_log (
        id TEXT PRIMARY KEY,
        timestamp TEXT NOT NULL,
        action TEXT NOT NULL,
        severity TEXT NOT NULL,
        component TEXT NOT NULL,
        message TEXT NOT NULL,
        details TEXT,
        user_id TEXT,
        ip_address TEXT,
        request_id TEXT,
        duration_ms REAL
    );

    CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
    CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);
    CREATE INDEX IF NOT EXISTS idx_audit_severity ON audit_log(severity);
    CREATE INDEX IF NOT EXISTS idx_audit_component ON audit_log(component);
    CREATE INDEX IF NOT EXISTS idx_audit_request_id ON audit_log(request_id);
    """

    def __init__(self, db_path: str = None):
        """Initialize audit logger"""
        self.db_path = db_path or derive_audit_db_path(settings.database_url)
        self._local = threading.local()
        self._init_db()
        logger.info(f"BOB Audit Logger initialized: {self.db_path}")

    def _init_db(self):
        """Initialize database"""
        with self._connection() as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()

    @contextmanager
    def _connection(self):
        """Get thread-local connection"""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            if self.db_path != ":memory:":
                from pathlib import Path
                Path(self.db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
            self._local.conn.row_factory = sqlite3.Row
            self._local.conn.execute("PRAGMA busy_timeout = 30000")
            self._local.conn.execute("PRAGMA journal_mode = WAL")
            self._local.conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield self._local.conn
        except Exception:
            self._local.conn.rollback()
            raise

    # =========================================================================
    # Logging Methods
    # =========================================================================

    def log(
        self,
        action: AuditAction,
        component: str,
        message: str,
        details: dict[str, Any] = None,
        severity: AuditSeverity = AuditSeverity.INFO,
        user_id: str = None,
        ip_address: str = None,
        request_id: str = None,
        duration_ms: float = None
    ) -> str:
        """
        Log an audit entry

        Returns:
            Entry ID
        """
        import uuid

        entry_id = str(uuid.uuid4())
        timestamp = utc_iso()

        with self._connection() as conn:
            conn.execute("""
                INSERT INTO audit_log (id, timestamp, action, severity, component, message, details, user_id, ip_address, request_id, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry_id,
                timestamp,
                action.value,
                severity.value,
                component,
                message,
                json.dumps(details) if details else None,
                user_id,
                ip_address,
                request_id,
                duration_ms
            ))
            conn.commit()

        # Also log to standard logger
        log_level = {
            AuditSeverity.DEBUG: logging.DEBUG,
            AuditSeverity.INFO: logging.INFO,
            AuditSeverity.WARNING: logging.WARNING,
            AuditSeverity.ERROR: logging.ERROR,
            AuditSeverity.CRITICAL: logging.CRITICAL
        }.get(severity, logging.INFO)

        logger.log(log_level, f"[AUDIT] {action.value}: {message}")

        return entry_id

    # Convenience methods
    def log_email_sent(self, recipient: str, subject: str, request_id: str = None, **kwargs):
        """Log email sent"""
        return self.log(
            AuditAction.EMAIL_SENT,
            "sender",
            f"Email sent to {recipient}",
            {"recipient": recipient, "subject": subject, **kwargs},
            request_id=request_id
        )

    def log_email_failed(self, recipient: str, error: str, **kwargs):
        """Log email failure"""
        return self.log(
            AuditAction.EMAIL_FAILED,
            "sender",
            f"Email failed to {recipient}: {error}",
            {"recipient": recipient, "error": error, **kwargs},
            severity=AuditSeverity.ERROR
        )

    def log_queue_operation(self, action: AuditAction, job_id: str, message: str, **kwargs):
        """Log queue operation"""
        return self.log(
            action,
            "queue",
            message,
            {"job_id": job_id, **kwargs}
        )

    def log_campaign_operation(self, action: AuditAction, campaign_id: str, message: str, **kwargs):
        """Log campaign operation"""
        return self.log(
            action,
            "campaigns",
            message,
            {"campaign_id": campaign_id, **kwargs}
        )

    def log_system_error(self, component: str, error: str, **kwargs):
        """Log system error"""
        return self.log(
            AuditAction.SYSTEM_ERROR,
            component,
            f"System error: {error}",
            {"error": error, **kwargs},
            severity=AuditSeverity.ERROR
        )

    def log_api_request(self, method: str, path: str, status: int, duration_ms: float, ip: str = None, **kwargs):
        """Log API request"""
        severity = AuditSeverity.INFO if status < 400 else AuditSeverity.WARNING if status < 500 else AuditSeverity.ERROR
        return self.log(
            AuditAction.API_REQUEST,
            "api",
            f"{method} {path} -> {status}",
            {"method": method, "path": path, "status": status, **kwargs},
            severity=severity,
            ip_address=ip,
            duration_ms=duration_ms
        )

    # =========================================================================
    # Query Methods
    # =========================================================================

    def query(
        self,
        action: AuditAction = None,
        component: str = None,
        severity: AuditSeverity = None,
        start_time: str = None,
        end_time: str = None,
        limit: int = 100,
        offset: int = 0
    ) -> list[AuditEntry]:
        """Query audit logs"""
        conditions = []
        params = []

        if action:
            conditions.append("action = ?")
            params.append(action.value)
        if component:
            conditions.append("component = ?")
            params.append(component)
        if severity:
            conditions.append("severity = ?")
            params.append(severity.value)
        if start_time:
            conditions.append("timestamp >= ?")
            params.append(start_time)
        if end_time:
            conditions.append("timestamp <= ?")
            params.append(end_time)

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        with self._connection() as conn:
            rows = conn.execute(f"""
                SELECT * FROM audit_log
                WHERE {where_clause}
                ORDER BY timestamp DESC
                LIMIT ? OFFSET ?
            """, (*params, limit, offset)).fetchall()

            return [self._row_to_entry(row) for row in rows]

    def _row_to_entry(self, row: sqlite3.Row) -> AuditEntry:
        """Convert row to AuditEntry"""
        return AuditEntry(
            id=row['id'],
            timestamp=row['timestamp'],
            action=AuditAction(row['action']),
            severity=AuditSeverity(row['severity']),
            component=row['component'],
            message=row['message'],
            details=json.loads(row['details']) if row['details'] else {},
            user_id=row['user_id'],
            ip_address=row['ip_address'],
            request_id=row['request_id'],
            duration_ms=row['duration_ms']
        )

    def get_stats(self, hours: int = 24) -> dict[str, Any]:
        """Get audit statistics"""
        start_time = utc_iso(utc_now() - timedelta(hours=hours))

        with self._connection() as conn:
            # Count by action
            actions = conn.execute("""
                SELECT action, COUNT(*) as count
                FROM audit_log
                WHERE timestamp >= ?
                GROUP BY action
            """, (start_time,)).fetchall()

            # Count by severity
            severities = conn.execute("""
                SELECT severity, COUNT(*) as count
                FROM audit_log
                WHERE timestamp >= ?
                GROUP BY severity
            """, (start_time,)).fetchall()

            # Count by component
            components = conn.execute("""
                SELECT component, COUNT(*) as count
                FROM audit_log
                WHERE timestamp >= ?
                GROUP BY component
            """, (start_time,)).fetchall()

            return {
                "period_hours": hours,
                "by_action": {row['action']: row['count'] for row in actions},
                "by_severity": {row['severity']: row['count'] for row in severities},
                "by_component": {row['component']: row['count'] for row in components},
                "total_entries": sum(row['count'] for row in actions)
            }

    def cleanup(self, days: int = 90) -> int:
        """Clean up old audit logs"""
        cutoff = utc_iso(utc_now() - timedelta(days=days))

        with self._connection() as conn:
            cursor = conn.execute(
                "DELETE FROM audit_log WHERE timestamp < ?",
                (cutoff,)
            )
            conn.commit()
            return cursor.rowcount


# =============================================================================
# Global Instance
# =============================================================================

_audit_logger: AuditLogger | None = None
_audit_loggers_by_path: dict[str, AuditLogger] = {}
_audit_lock = threading.Lock()


def get_audit_logger() -> AuditLogger:
    """Get global audit logger instance"""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


def get_audit_logger_for_db(main_db_path: str) -> AuditLogger:
    """Return a cached AuditLogger colocated beside ``main_db_path``."""
    audit_path = derive_audit_db_path(main_db_path)
    if audit_path == ":memory:":
        return AuditLogger(":memory:")
    with _audit_lock:
        existing = _audit_loggers_by_path.get(audit_path)
        if existing is None:
            existing = AuditLogger(audit_path)
            _audit_loggers_by_path[audit_path] = existing
        return existing


# Convenience function
def audit(action: AuditAction, component: str, message: str, **kwargs):
    """Quick audit log"""
    return get_audit_logger().log(action, component, message, **kwargs)
