"""
BOB Mailer - Analytics
Break Ordinary Boundaries

Comprehensive email analytics and metrics tracking
"""

import json
import sqlite3
from datetime import timedelta
from typing import Any
from dataclasses import dataclass, asdict
from contextlib import contextmanager
import threading
import logging

from .config import settings
from .time_utils import utc_iso, utc_now

logger = logging.getLogger(__name__)


@dataclass
class EmailMetrics:
    """Email performance metrics"""
    total_sent: int = 0
    total_delivered: int = 0
    total_opened: int = 0
    total_clicked: int = 0
    total_bounced: int = 0
    total_soft_bounced: int = 0
    total_complained: int = 0
    total_unsubscribed: int = 0
    total_failed: int = 0

    @property
    def delivery_rate(self) -> float:
        """Percentage of emails delivered"""
        return (self.total_delivered / self.total_sent * 100) if self.total_sent > 0 else 0

    @property
    def open_rate(self) -> float:
        """Percentage of delivered emails opened"""
        return (self.total_opened / self.total_delivered * 100) if self.total_delivered > 0 else 0

    @property
    def click_rate(self) -> float:
        """Percentage of opened emails clicked"""
        return (self.total_clicked / self.total_opened * 100) if self.total_opened > 0 else 0

    @property
    def bounce_rate(self) -> float:
        """Percentage of emails bounced"""
        return (self.total_bounced / self.total_sent * 100) if self.total_sent > 0 else 0

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "delivery_rate": round(self.delivery_rate, 2),
            "open_rate": round(self.open_rate, 2),
            "click_rate": round(self.click_rate, 2),
            "bounce_rate": round(self.bounce_rate, 2)
        }


@dataclass
class TimeSeriesPoint:
    """Single point in time series data"""
    timestamp: str
    sent: int = 0
    delivered: int = 0
    opened: int = 0
    clicked: int = 0
    bounced: int = 0
    failed: int = 0


class Analytics:
    """
    BOB Mailer Analytics Engine
    Break Ordinary Boundaries

    Tracks comprehensive email metrics including:
    - Delivery rates
    - Open/click rates
    - Bounce rates
    - Time series data
    - Per-campaign analytics
    - Geographic data (when available)
    """

    SCHEMA = """
    -- Email events for analytics
    CREATE TABLE IF NOT EXISTS analytics_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        job_id TEXT,
        campaign_id TEXT,
        recipient TEXT,
        timestamp TEXT NOT NULL,
        metadata TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE INDEX IF NOT EXISTS idx_analytics_type ON analytics_events(event_type);
    CREATE INDEX IF NOT EXISTS idx_analytics_timestamp ON analytics_events(timestamp);
    CREATE INDEX IF NOT EXISTS idx_analytics_campaign ON analytics_events(campaign_id);
    CREATE INDEX IF NOT EXISTS idx_analytics_job ON analytics_events(job_id);

    -- Daily aggregates for fast querying
    CREATE TABLE IF NOT EXISTS analytics_daily (
        date TEXT PRIMARY KEY,
        sent INTEGER DEFAULT 0,
        delivered INTEGER DEFAULT 0,
        opened INTEGER DEFAULT 0,
        clicked INTEGER DEFAULT 0,
        bounced INTEGER DEFAULT 0,
        soft_bounced INTEGER DEFAULT 0,
        complained INTEGER DEFAULT 0,
        unsubscribed INTEGER DEFAULT 0,
        deferred INTEGER DEFAULT 0,
        dropped INTEGER DEFAULT 0,
        failed INTEGER DEFAULT 0,
        unique_opens INTEGER DEFAULT 0,
        unique_clicks INTEGER DEFAULT 0
    );

    -- Campaign metrics
    CREATE TABLE IF NOT EXISTS campaign_metrics (
        campaign_id TEXT PRIMARY KEY,
        name TEXT,
        created_at TEXT,
        sent INTEGER DEFAULT 0,
        delivered INTEGER DEFAULT 0,
        opened INTEGER DEFAULT 0,
        clicked INTEGER DEFAULT 0,
        bounced INTEGER DEFAULT 0,
        soft_bounced INTEGER DEFAULT 0,
        complained INTEGER DEFAULT 0,
        unsubscribed INTEGER DEFAULT 0,
        deferred INTEGER DEFAULT 0,
        dropped INTEGER DEFAULT 0,
        failed INTEGER DEFAULT 0,
        metadata TEXT
    );
    """

    EVENT_COLUMNS = {
        "sent": "sent",
        "delivered": "delivered",
        "opened": "opened",
        "clicked": "clicked",
        "bounced": "bounced",
        "hard_bounced": "bounced",
        "soft_bounced": "soft_bounced",
        "complained": "complained",
        "unsubscribed": "unsubscribed",
        "deferred": "deferred",
        "dropped": "dropped",
        "failed": "failed",
    }

    def __init__(self, db_path: str = None):
        """Initialize analytics engine"""
        self.db_path = db_path or settings.database_url.replace('sqlite:///', '')
        self._local = threading.local()
        self._init_db()
        logger.info("BOB Analytics initialized")

    def _init_db(self):
        """Initialize analytics tables"""
        with self._connection() as conn:
            conn.executescript(self.SCHEMA)
            self._ensure_columns(conn)
            conn.commit()

    @staticmethod
    def _ensure_columns(conn):
        """Add v3 event aggregate columns to an existing analytics database."""
        for table in ("analytics_daily", "campaign_metrics"):
            columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name in ("soft_bounced", "unsubscribed", "deferred", "dropped"):
                if name not in columns:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} INTEGER DEFAULT 0")

    @contextmanager
    def _connection(self):
        """Get thread-local database connection"""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            from pathlib import Path
            if self.db_path != ":memory:":
                Path(self.db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
            self._local.conn.row_factory = sqlite3.Row
            self._local.conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn.execute("PRAGMA busy_timeout = 30000")
            self._local.conn.execute("PRAGMA journal_mode = WAL")
            self._local.conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield self._local.conn
        except Exception:
            self._local.conn.rollback()
            raise

    # =========================================================================
    # Event Tracking
    # =========================================================================

    def track_event(
        self,
        event_type: str,
        job_id: str = None,
        campaign_id: str = None,
        recipient: str = None,
        metadata: dict = None
    ):
        """
        Track an email event

        Args:
            event_type: Event type (sent, delivered, opened, clicked, bounced, complained, failed)
            job_id: Associated job ID
            campaign_id: Campaign ID
            recipient: Recipient email
            metadata: Additional metadata
        """
        event_type = str(event_type or "").strip().lower()
        column = self.EVENT_COLUMNS.get(event_type)
        if not column:
            raise ValueError(f"Unsupported analytics event type: {event_type}")

        timestamp = utc_iso()
        date = timestamp[:10]

        with self._connection() as conn:
            # Insert event
            conn.execute("""
                INSERT INTO analytics_events (event_type, job_id, campaign_id, recipient, timestamp, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (event_type, job_id, campaign_id, recipient, timestamp, json.dumps(metadata) if metadata else None))

            # Update daily aggregate
            conn.execute(f"""
                INSERT INTO analytics_daily (date, {column})
                VALUES (?, 1)
                ON CONFLICT(date) DO UPDATE SET {column} = {column} + 1
            """, (date,))

            # Update campaign metrics if applicable
            if campaign_id:
                conn.execute(f"""
                    INSERT INTO campaign_metrics (campaign_id, {column})
                    VALUES (?, 1)
                    ON CONFLICT(campaign_id) DO UPDATE SET {column} = {column} + 1
                """, (campaign_id,))

            conn.commit()

        logger.debug(f"Tracked event: {event_type} for job {job_id}")

    def track_sent(self, job_id: str, recipient: str = None, campaign_id: str = None):
        """Track email sent"""
        self.track_event("sent", job_id=job_id, recipient=recipient, campaign_id=campaign_id)

    def track_delivered(self, job_id: str, recipient: str = None, campaign_id: str = None):
        """Track email delivered"""
        self.track_event("delivered", job_id=job_id, recipient=recipient, campaign_id=campaign_id)

    def track_opened(self, job_id: str, recipient: str = None, campaign_id: str = None, metadata: dict = None):
        """Track email opened"""
        self.track_event("opened", job_id=job_id, recipient=recipient, campaign_id=campaign_id, metadata=metadata)

    def track_clicked(self, job_id: str, recipient: str = None, campaign_id: str = None, url: str = None):
        """Track link clicked"""
        self.track_event("clicked", job_id=job_id, recipient=recipient, campaign_id=campaign_id,
                         metadata={"url": url} if url else None)

    def track_bounced(self, job_id: str, recipient: str = None, campaign_id: str = None, bounce_type: str = None):
        """Track email bounced"""
        normalized_type = str(bounce_type or "").lower()
        event_type = "soft_bounced" if "soft" in normalized_type else "bounced"
        self.track_event(event_type, job_id=job_id, recipient=recipient, campaign_id=campaign_id,
                         metadata={"bounce_type": bounce_type} if bounce_type else None)

    def track_complained(self, job_id: str, recipient: str = None, campaign_id: str = None, complaint_type: str = None):
        """Track spam/feedback-loop complaint"""
        self.track_event(
            "complained",
            job_id=job_id,
            recipient=recipient,
            campaign_id=campaign_id,
            metadata={"complaint_type": complaint_type} if complaint_type else None,
        )

    def track_unsubscribed(self, job_id: str, recipient: str = None, campaign_id: str = None):
        """Track recipient unsubscribe"""
        self.track_event("unsubscribed", job_id=job_id, recipient=recipient, campaign_id=campaign_id)

    def track_failed(self, job_id: str, recipient: str = None, campaign_id: str = None, error: str = None):
        """Track send failure"""
        self.track_event("failed", job_id=job_id, recipient=recipient, campaign_id=campaign_id,
                         metadata={"error": error} if error else None)

    # =========================================================================
    # Metrics Retrieval
    # =========================================================================

    def get_metrics(self, days: int = 30) -> EmailMetrics:
        """
        Get aggregated metrics for the specified period

        Args:
            days: Number of days to include (0 = today only)

        Returns:
            EmailMetrics object
        """
        cutoff = (utc_now() - timedelta(days=max(0, days))).strftime('%Y-%m-%d')

        with self._connection() as conn:
            row = conn.execute("""
                SELECT
                    COALESCE(SUM(sent), 0) as total_sent,
                    COALESCE(SUM(delivered), 0) as total_delivered,
                    COALESCE(SUM(opened), 0) as total_opened,
                    COALESCE(SUM(clicked), 0) as total_clicked,
                    COALESCE(SUM(bounced), 0) as total_bounced,
                    COALESCE(SUM(soft_bounced), 0) as total_soft_bounced,
                    COALESCE(SUM(complained), 0) as total_complained,
                    COALESCE(SUM(unsubscribed), 0) as total_unsubscribed,
                    COALESCE(SUM(failed), 0) as total_failed
                FROM analytics_daily
                WHERE date >= ?
            """, (cutoff,)).fetchone()

            if row:
                return EmailMetrics(
                    total_sent=row['total_sent'],
                    total_delivered=row['total_delivered'],
                    total_opened=row['total_opened'],
                    total_clicked=row['total_clicked'],
                    total_bounced=row['total_bounced'],
                    total_soft_bounced=row['total_soft_bounced'],
                    total_complained=row['total_complained'],
                    total_unsubscribed=row['total_unsubscribed'],
                    total_failed=row['total_failed']
                )

            return EmailMetrics()

    def get_daily_metrics(self, days: int = 7) -> list[dict[str, Any]]:
        """
        Get daily metrics time series

        Args:
            days: Number of days

        Returns:
            List of daily metric dicts
        """
        cutoff = (utc_now() - timedelta(days=days)).strftime('%Y-%m-%d')

        with self._connection() as conn:
            rows = conn.execute("""
                SELECT * FROM analytics_daily
                WHERE date >= ?
                ORDER BY date ASC
            """, (cutoff,)).fetchall()

            return [dict(row) for row in rows]

    def get_hourly_metrics(self, hours: int = 24) -> list[dict[str, Any]]:
        """
        Get hourly metrics from events

        Args:
            hours: Number of hours

        Returns:
            List of hourly metric dicts
        """
        cutoff = utc_iso(utc_now() - timedelta(hours=hours))

        with self._connection() as conn:
            rows = conn.execute("""
                SELECT
                    strftime('%Y-%m-%d %H:00:00', timestamp) as hour,
                    event_type,
                    COUNT(*) as count
                FROM analytics_events
                WHERE timestamp >= ?
                GROUP BY hour, event_type
                ORDER BY hour ASC
            """, (cutoff,)).fetchall()

            # Pivot the data
            hourly = {}
            for row in rows:
                hour = row['hour']
                if hour not in hourly:
                    hourly[hour] = {
                        'hour': hour, 'sent': 0, 'delivered': 0, 'opened': 0,
                        'clicked': 0, 'bounced': 0, 'soft_bounced': 0,
                        'complained': 0, 'unsubscribed': 0, 'failed': 0,
                    }
                metric_name = self.EVENT_COLUMNS.get(row['event_type'], row['event_type'])
                if metric_name in hourly[hour]:
                    hourly[hour][metric_name] += row['count']

            return list(hourly.values())

    def get_campaign_metrics(self, campaign_id: str) -> dict[str, Any] | None:
        """
        Get metrics for a specific campaign

        Args:
            campaign_id: Campaign ID

        Returns:
            Campaign metrics dict or None
        """
        with self._connection() as conn:
            row = conn.execute("""
                SELECT * FROM campaign_metrics WHERE campaign_id = ?
            """, (campaign_id,)).fetchone()

            if row:
                data = dict(row)
                # Calculate rates
                if data['sent'] > 0:
                    data['delivery_rate'] = round(data['delivered'] / data['sent'] * 100, 2)
                    data['bounce_rate'] = round(data['bounced'] / data['sent'] * 100, 2)
                if data['delivered'] > 0:
                    data['open_rate'] = round(data['opened'] / data['delivered'] * 100, 2)
                if data['opened'] > 0:
                    data['click_rate'] = round(data['clicked'] / data['opened'] * 100, 2)
                return data

            return None

    def get_top_campaigns(self, limit: int = 10) -> list[dict[str, Any]]:
        """
        Get top performing campaigns by volume

        Args:
            limit: Max campaigns to return

        Returns:
            List of campaign metrics
        """
        with self._connection() as conn:
            rows = conn.execute("""
                SELECT * FROM campaign_metrics
                ORDER BY sent DESC
                LIMIT ?
            """, (limit,)).fetchall()

            return [dict(row) for row in rows]

    def get_summary(self) -> dict[str, Any]:
        """
        Get comprehensive analytics summary

        Returns:
            Summary dict with all key metrics
        """
        today_metrics = self.get_metrics(days=0)
        week_metrics = self.get_metrics(days=7)
        month_metrics = self.get_metrics(days=30)

        return {
            "today": today_metrics.to_dict(),
            "this_week": week_metrics.to_dict(),
            "this_month": month_metrics.to_dict(),
            "daily_trend": self.get_daily_metrics(days=7),
            "top_campaigns": self.get_top_campaigns(limit=5)
        }

    # =========================================================================
    # Cleanup
    # =========================================================================

    def cleanup_old_events(self, days: int = 90) -> int:
        """
        Delete events older than N days

        Args:
            days: Delete events older than this

        Returns:
            Number of deleted events
        """
        cutoff = utc_iso(utc_now() - timedelta(days=days))

        with self._connection() as conn:
            cursor = conn.execute("""
                DELETE FROM analytics_events WHERE timestamp < ?
            """, (cutoff,))
            conn.commit()
            return cursor.rowcount


# Global analytics instance
_analytics: Analytics | None = None


def get_analytics() -> Analytics:
    """Get global analytics instance"""
    global _analytics
    if _analytics is None:
        _analytics = Analytics()
    return _analytics
