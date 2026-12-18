"""
BOB Mailer - Campaign Management
Break Ordinary Boundaries

Advanced campaign management with A/B testing support
"""

import json
import uuid
import math
import sqlite3
from typing import Any
from dataclasses import dataclass, field
from enum import Enum
from contextlib import contextmanager
import threading
import logging
import hashlib

from .config import settings
from .sanitize import sanitize_email_list
from .time_utils import utc_iso
import builtins

logger = logging.getLogger(__name__)


class CampaignStatus(Enum):
    """Campaign status"""
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class VariantType(Enum):
    """A/B test variant type"""
    SUBJECT = "subject"
    CONTENT = "content"
    SENDER = "sender"
    SEND_TIME = "send_time"


@dataclass
class Variant:
    """A/B test variant"""
    id: str
    name: str
    type: VariantType
    value: Any
    weight: float = 1.0  # Distribution weight
    sent: int = 0
    delivered: int = 0
    opened: int = 0
    clicked: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value,
            "value": self.value,
            "weight": self.weight,
            "metrics": {
                "sent": self.sent,
                "delivered": self.delivered,
                "opened": self.opened,
                "clicked": self.clicked,
                "open_rate": round(self.opened / self.delivered * 100, 2) if self.delivered > 0 else 0,
                "click_rate": round(self.clicked / self.opened * 100, 2) if self.opened > 0 else 0
            }
        }

    def to_storage_dict(self) -> dict[str, Any]:
        """Serialize without Enum instances for SQLite JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value,
            "value": self.value,
            "weight": self.weight,
            "sent": self.sent,
            "delivered": self.delivered,
            "opened": self.opened,
            "clicked": self.clicked,
        }


@dataclass
class Campaign:
    """Email campaign"""
    id: str
    name: str
    status: CampaignStatus
    subject: str
    html_content: str
    text_content: str | None = None
    from_email: str | None = None
    from_name: str | None = None
    reply_to: str | None = None

    # Audience
    recipients: list[str] = field(default_factory=list)
    segment_id: str | None = None

    # Scheduling
    scheduled_at: str | None = None
    send_window_start: str | None = None  # HH:MM format
    send_window_end: str | None = None
    timezone: str = "UTC"

    # A/B Testing
    is_ab_test: bool = False
    variants: list[Variant] = field(default_factory=list)
    winner_criteria: str = "open_rate"  # open_rate, click_rate, manual
    auto_select_winner: bool = True
    test_duration_hours: int = 24
    test_percentage: float = 20.0  # % of recipients for testing

    # Tracking
    track_opens: bool = True
    track_clicks: bool = True
    client_reference: str | None = None

    # Metadata
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_iso)
    updated_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None

    # Metrics
    total_recipients: int = 0
    total_sent: int = 0
    total_delivered: int = 0
    total_opened: int = 0
    total_clicked: int = 0
    total_bounced: int = 0
    total_soft_bounced: int = 0
    total_complained: int = 0
    total_unsubscribed: int = 0

    def to_dict(self) -> dict[str, Any]:
        data = {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "subject": self.subject,
            "from_email": self.from_email,
            "from_name": self.from_name,
            "total_recipients": self.total_recipients,
            "scheduled_at": self.scheduled_at,
            "is_ab_test": self.is_ab_test,
            "variants": [v.to_dict() for v in self.variants] if self.variants else [],
            "tags": self.tags,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "metrics": {
                "sent": self.total_sent,
                "delivered": self.total_delivered,
                "opened": self.total_opened,
                "clicked": self.total_clicked,
                "bounced": self.total_bounced,
                "soft_bounced": self.total_soft_bounced,
                "complained": self.total_complained,
                "delivery_rate": round(self.total_delivered / self.total_sent * 100, 2) if self.total_sent > 0 else 0,
                "open_rate": round(self.total_opened / self.total_delivered * 100, 2) if self.total_delivered > 0 else 0,
                "click_rate": round(self.total_clicked / self.total_opened * 100, 2) if self.total_opened > 0 else 0
            }
        }
        return data


class CampaignManager:
    """
    BOB Mailer Campaign Manager
    Break Ordinary Boundaries

    Features:
    - Campaign CRUD operations
    - A/B testing with statistical significance
    - Scheduled sending
    - Send time optimization
    - Audience segmentation
    """

    SCHEMA = """
    -- Campaigns
    CREATE TABLE IF NOT EXISTS campaigns (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft',
        subject TEXT NOT NULL,
        html_content TEXT NOT NULL,
        text_content TEXT,
        from_email TEXT,
        from_name TEXT,
        reply_to TEXT,
        recipients TEXT,  -- JSON array
        segment_id TEXT,
        scheduled_at TEXT,
        send_window_start TEXT,
        send_window_end TEXT,
        timezone TEXT DEFAULT 'UTC',
        is_ab_test INTEGER DEFAULT 0,
        variants TEXT,  -- JSON array
        winner_criteria TEXT DEFAULT 'open_rate',
        auto_select_winner INTEGER DEFAULT 1,
        test_duration_hours INTEGER DEFAULT 24,
        test_percentage REAL DEFAULT 20.0,
        track_opens INTEGER DEFAULT 1,
        track_clicks INTEGER DEFAULT 1,
        client_reference TEXT,
        tags TEXT,  -- JSON array
        metadata TEXT,  -- JSON object
        created_at TEXT NOT NULL,
        updated_at TEXT,
        started_at TEXT,
        completed_at TEXT,
        total_recipients INTEGER DEFAULT 0,
        total_sent INTEGER DEFAULT 0,
        total_delivered INTEGER DEFAULT 0,
        total_opened INTEGER DEFAULT 0,
        total_clicked INTEGER DEFAULT 0,
        total_bounced INTEGER DEFAULT 0,
        total_soft_bounced INTEGER DEFAULT 0,
        total_complained INTEGER DEFAULT 0,
        total_unsubscribed INTEGER DEFAULT 0
    );

    CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);
    CREATE INDEX IF NOT EXISTS idx_campaigns_scheduled ON campaigns(scheduled_at);
    CREATE INDEX IF NOT EXISTS idx_campaigns_created ON campaigns(created_at);

    -- Campaign recipients (for tracking)
    CREATE TABLE IF NOT EXISTS campaign_recipients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        campaign_id TEXT NOT NULL,
        email TEXT NOT NULL,
        variant_id TEXT,
        status TEXT DEFAULT 'pending',  -- pending, sent, delivered, opened, clicked, bounced, unsubscribed
        job_id TEXT,
        queued_at TEXT,
        sent_at TEXT,
        delivered_at TEXT,
        opened_at TEXT,
        clicked_at TEXT,
        bounced_at TEXT,
        soft_bounced_at TEXT,
        complained_at TEXT,
        unsubscribed_at TEXT,
        cancelled_at TEXT,
        metadata TEXT,
        FOREIGN KEY (campaign_id) REFERENCES campaigns(id),
        UNIQUE(campaign_id, email)
    );

    CREATE INDEX IF NOT EXISTS idx_cr_campaign ON campaign_recipients(campaign_id);
    CREATE INDEX IF NOT EXISTS idx_cr_email ON campaign_recipients(email);
    CREATE INDEX IF NOT EXISTS idx_cr_status ON campaign_recipients(status);
    CREATE INDEX IF NOT EXISTS idx_cr_variant ON campaign_recipients(variant_id);

    -- A/B Test Results
    CREATE TABLE IF NOT EXISTS ab_test_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        campaign_id TEXT NOT NULL,
        variant_id TEXT NOT NULL,
        calculated_at TEXT NOT NULL,
        sent INTEGER DEFAULT 0,
        delivered INTEGER DEFAULT 0,
        opened INTEGER DEFAULT 0,
        clicked INTEGER DEFAULT 0,
        open_rate REAL DEFAULT 0,
        click_rate REAL DEFAULT 0,
        is_winner INTEGER DEFAULT 0,
        confidence REAL DEFAULT 0,
        FOREIGN KEY (campaign_id) REFERENCES campaigns(id)
    );

    CREATE INDEX IF NOT EXISTS idx_ab_campaign ON ab_test_results(campaign_id);
    """

    def __init__(self, db_path: str = None):
        """Initialize campaign manager"""
        self.db_path = db_path or settings.database_url.replace('sqlite:///', '')
        self._local = threading.local()
        self._init_db()
        logger.info("BOB Campaign Manager initialized")

    def _init_db(self):
        """Initialize database tables"""
        with self._connection() as conn:
            conn.executescript(self.SCHEMA)
            self._ensure_columns(conn)
            conn.commit()

    @staticmethod
    def _ensure_columns(conn):
        """Migrate campaign tables created by v2 without destructive replacement."""
        campaign_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(campaigns)").fetchall()
        }
        for name, definition in (
            ("total_soft_bounced", "INTEGER DEFAULT 0"),
            ("total_complained", "INTEGER DEFAULT 0"),
        ):
            if name not in campaign_columns:
                conn.execute(f"ALTER TABLE campaigns ADD COLUMN {name} {definition}")

        recipient_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(campaign_recipients)").fetchall()
        }
        for name in (
            "queued_at", "bounced_at", "soft_bounced_at", "complained_at",
            "unsubscribed_at", "cancelled_at",
        ):
            if name not in recipient_columns:
                conn.execute(f"ALTER TABLE campaign_recipients ADD COLUMN {name} TEXT")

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
    # Campaign CRUD
    # =========================================================================

    def create(
        self,
        name: str,
        subject: str,
        html_content: str,
        **kwargs
    ) -> Campaign:
        """
        Create a new campaign

        Args:
            name: Campaign name
            subject: Email subject
            html_content: HTML content
            **kwargs: Additional campaign attributes

        Returns:
            Created campaign
        """
        if not str(name).strip() or not str(subject).strip() or not str(html_content).strip():
            raise ValueError("Campaign name, subject, and HTML content are required")

        raw_recipients = kwargs.get("recipients", []) or []
        if raw_recipients:
            recipient_result = sanitize_email_list(raw_recipients)
            if recipient_result.errors:
                raise ValueError("Invalid campaign recipient list: " + "; ".join(recipient_result.errors))
            recipients = recipient_result.value
        else:
            recipients = []

        campaign_id = str(uuid.uuid4())

        campaign = Campaign(
            id=campaign_id,
            name=name,
            status=CampaignStatus.DRAFT,
            subject=subject,
            html_content=html_content,
            text_content=kwargs.get('text_content'),
            from_email=kwargs.get('from_email', settings.zeptomail_from_email),
            from_name=kwargs.get('from_name', settings.zeptomail_from_name),
            reply_to=kwargs.get('reply_to'),
            recipients=recipients,
            segment_id=kwargs.get('segment_id'),
            scheduled_at=kwargs.get('scheduled_at'),
            send_window_start=kwargs.get('send_window_start'),
            send_window_end=kwargs.get('send_window_end'),
            timezone=kwargs.get('timezone', 'UTC'),
            is_ab_test=kwargs.get('is_ab_test', False),
            variants=[],
            winner_criteria=kwargs.get('winner_criteria', 'open_rate'),
            auto_select_winner=kwargs.get('auto_select_winner', True),
            test_duration_hours=kwargs.get('test_duration_hours', 24),
            test_percentage=kwargs.get('test_percentage', 20.0),
            track_opens=kwargs.get('track_opens', True),
            track_clicks=kwargs.get('track_clicks', True),
            client_reference=kwargs.get('client_reference'),
            tags=kwargs.get('tags', []),
            metadata=kwargs.get('metadata', {})
        )

        campaign.total_recipients = len(campaign.recipients)

        # Save to database
        self._save(campaign)

        logger.info(f"Created campaign: {campaign_id} ({name})")
        return campaign

    def _save(self, campaign: Campaign):
        """Save campaign to database"""
        with self._connection() as conn:
            conn.execute("""
                INSERT INTO campaigns (
                    id, name, status, subject, html_content, text_content,
                    from_email, from_name, reply_to, recipients, segment_id,
                    scheduled_at, send_window_start, send_window_end, timezone,
                    is_ab_test, variants, winner_criteria, auto_select_winner,
                    test_duration_hours, test_percentage, track_opens, track_clicks,
                    client_reference, tags, metadata, created_at, updated_at,
                    started_at, completed_at, total_recipients, total_sent,
                    total_delivered, total_opened, total_clicked, total_bounced,
                    total_soft_bounced, total_complained, total_unsubscribed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    status = excluded.status,
                    subject = excluded.subject,
                    html_content = excluded.html_content,
                    text_content = excluded.text_content,
                    from_email = excluded.from_email,
                    from_name = excluded.from_name,
                    reply_to = excluded.reply_to,
                    recipients = excluded.recipients,
                    segment_id = excluded.segment_id,
                    scheduled_at = excluded.scheduled_at,
                    send_window_start = excluded.send_window_start,
                    send_window_end = excluded.send_window_end,
                    timezone = excluded.timezone,
                    is_ab_test = excluded.is_ab_test,
                    variants = excluded.variants,
                    winner_criteria = excluded.winner_criteria,
                    auto_select_winner = excluded.auto_select_winner,
                    test_duration_hours = excluded.test_duration_hours,
                    test_percentage = excluded.test_percentage,
                    track_opens = excluded.track_opens,
                    track_clicks = excluded.track_clicks,
                    client_reference = excluded.client_reference,
                    tags = excluded.tags,
                    metadata = excluded.metadata,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    total_recipients = excluded.total_recipients,
                    total_sent = excluded.total_sent,
                    total_delivered = excluded.total_delivered,
                    total_opened = excluded.total_opened,
                    total_clicked = excluded.total_clicked,
                    total_bounced = excluded.total_bounced,
                    total_soft_bounced = excluded.total_soft_bounced,
                    total_complained = excluded.total_complained,
                    total_unsubscribed = excluded.total_unsubscribed
            """, (
                campaign.id, campaign.name, campaign.status.value,
                campaign.subject, campaign.html_content, campaign.text_content,
                campaign.from_email, campaign.from_name, campaign.reply_to,
                json.dumps(campaign.recipients), campaign.segment_id,
                campaign.scheduled_at, campaign.send_window_start, campaign.send_window_end,
                campaign.timezone, int(campaign.is_ab_test),
                json.dumps([v.to_storage_dict() for v in campaign.variants] if campaign.variants else []),
                campaign.winner_criteria, int(campaign.auto_select_winner),
                campaign.test_duration_hours, campaign.test_percentage,
                int(campaign.track_opens), int(campaign.track_clicks),
                campaign.client_reference, json.dumps(campaign.tags),
                json.dumps(campaign.metadata), campaign.created_at, campaign.updated_at,
                campaign.started_at, campaign.completed_at, campaign.total_recipients,
                campaign.total_sent, campaign.total_delivered, campaign.total_opened,
                campaign.total_clicked, campaign.total_bounced, campaign.total_soft_bounced,
                campaign.total_complained, campaign.total_unsubscribed
            ))
            conn.commit()

    def get(self, campaign_id: str) -> Campaign | None:
        """Get campaign by ID"""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM campaigns WHERE id = ?",
                (campaign_id,)
            ).fetchone()

            if row:
                return self._row_to_campaign(row)

        return None

    def _row_to_campaign(self, row: sqlite3.Row) -> Campaign:
        """Convert database row to Campaign object"""
        variants_data = json.loads(row['variants'] or '[]')
        variants = []
        for v in variants_data:
            variants.append(Variant(
                id=v['id'],
                name=v['name'],
                type=VariantType(v['type']),
                value=v['value'],
                weight=v.get('weight', 1.0),
                sent=v.get('sent', 0),
                delivered=v.get('delivered', 0),
                opened=v.get('opened', 0),
                clicked=v.get('clicked', 0)
            ))

        return Campaign(
            id=row['id'],
            name=row['name'],
            status=CampaignStatus(row['status']),
            subject=row['subject'],
            html_content=row['html_content'],
            text_content=row['text_content'],
            from_email=row['from_email'],
            from_name=row['from_name'],
            reply_to=row['reply_to'],
            recipients=json.loads(row['recipients'] or '[]'),
            segment_id=row['segment_id'],
            scheduled_at=row['scheduled_at'],
            send_window_start=row['send_window_start'],
            send_window_end=row['send_window_end'],
            timezone=row['timezone'],
            is_ab_test=bool(row['is_ab_test']),
            variants=variants,
            winner_criteria=row['winner_criteria'],
            auto_select_winner=bool(row['auto_select_winner']),
            test_duration_hours=row['test_duration_hours'],
            test_percentage=row['test_percentage'],
            track_opens=bool(row['track_opens']),
            track_clicks=bool(row['track_clicks']),
            client_reference=row['client_reference'],
            tags=json.loads(row['tags'] or '[]'),
            metadata=json.loads(row['metadata'] or '{}'),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            started_at=row['started_at'],
            completed_at=row['completed_at'],
            total_recipients=row['total_recipients'],
            total_sent=row['total_sent'],
            total_delivered=row['total_delivered'],
            total_opened=row['total_opened'],
            total_clicked=row['total_clicked'],
            total_bounced=row['total_bounced'],
            total_soft_bounced=row['total_soft_bounced'] or 0,
            total_complained=row['total_complained'] or 0,
            total_unsubscribed=row['total_unsubscribed']
        )

    def list(
        self,
        status: CampaignStatus = None,
        limit: int = 50,
        offset: int = 0
    ) -> builtins.list[Campaign]:
        """List campaigns"""
        with self._connection() as conn:
            if status:
                rows = conn.execute("""
                    SELECT * FROM campaigns
                    WHERE status = ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                """, (status.value, limit, offset)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM campaigns
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                """, (limit, offset)).fetchall()

            return [self._row_to_campaign(row) for row in rows]

    _MUTABLE_UPDATE_FIELDS = frozenset({
        "name",
        "subject",
        "html_content",
        "text_content",
        "from_email",
        "from_name",
        "reply_to",
        "segment_id",
        "scheduled_at",
        "send_window_start",
        "send_window_end",
        "timezone",
        "winner_criteria",
        "auto_select_winner",
        "test_duration_hours",
        "test_percentage",
        "track_opens",
        "track_clicks",
        "client_reference",
        "tags",
        "metadata",
    })

    def update(self, campaign_id: str, **updates) -> Campaign | None:
        """Update allowed mutable fields on a draft or scheduled campaign."""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status not in [CampaignStatus.DRAFT, CampaignStatus.SCHEDULED]:
            raise ValueError("Cannot update campaign that has started")

        disallowed = set(updates) - self._MUTABLE_UPDATE_FIELDS - {"recipients"}
        if disallowed:
            raise ValueError(
                f"Cannot update protected or unknown campaign fields: {', '.join(sorted(disallowed))}"
            )

        if "recipients" in updates:
            raw_recipients = updates.pop("recipients") or []
            if raw_recipients:
                res = sanitize_email_list(raw_recipients)
                if res.errors:
                    raise ValueError("Invalid campaign recipient list: " + "; ".join(res.errors))
                campaign.recipients = res.value
            else:
                campaign.recipients = []
            campaign.total_recipients = len(campaign.recipients)

        for key, value in updates.items():
            setattr(campaign, key, value)

        campaign.updated_at = utc_iso()
        self._save(campaign)

        return campaign

    def delete(self, campaign_id: str) -> bool:
        """Delete campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return False

        if campaign.status == CampaignStatus.RUNNING:
            raise ValueError("Cannot delete running campaign")

        with self._connection() as conn:
            conn.execute("DELETE FROM campaign_recipients WHERE campaign_id = ?", (campaign_id,))
            conn.execute("DELETE FROM ab_test_results WHERE campaign_id = ?", (campaign_id,))
            conn.execute("DELETE FROM campaigns WHERE id = ?", (campaign_id,))
            conn.commit()

        return True

    def add_recipient(self, campaign_id: str, email: str) -> Campaign | None:
        """Add one normalized recipient to a draft or scheduled campaign."""
        campaign = self.get(campaign_id)
        if not campaign:
            return None
        if campaign.status not in (CampaignStatus.DRAFT, CampaignStatus.SCHEDULED):
            raise ValueError("Recipients can only be added before a campaign starts")
        result = sanitize_email_list([email])
        if not result.valid:
            raise ValueError("Invalid campaign recipient: " + "; ".join(result.errors))
        normalized = result.value[0]
        if normalized not in campaign.recipients:
            campaign.recipients.append(normalized)
            campaign.total_recipients = len(campaign.recipients)
            campaign.updated_at = utc_iso()
            self._save(campaign)
        return campaign

    # =========================================================================
    # A/B Testing
    # =========================================================================

    def add_variant(
        self,
        campaign_id: str,
        name: str,
        variant_type: VariantType,
        value: Any,
        weight: float = 1.0
    ) -> Variant | None:
        """
        Add A/B test variant to campaign

        Args:
            campaign_id: Campaign ID
            name: Variant name (e.g., "Subject A", "Subject B")
            variant_type: Type of variant
            value: Variant value
            weight: Distribution weight

        Returns:
            Created variant
        """
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.DRAFT:
            raise ValueError("Can only add variants to draft campaigns")
        if weight <= 0:
            raise ValueError("Variant weight must be greater than zero")

        variant = Variant(
            id=str(uuid.uuid4())[:8],
            name=name,
            type=variant_type,
            value=value,
            weight=weight
        )

        campaign.variants.append(variant)
        campaign.is_ab_test = True
        campaign.updated_at = utc_iso()
        self._save(campaign)

        logger.info(f"Added variant '{name}' to campaign {campaign_id}")
        return variant

    def remove_variant(self, campaign_id: str, variant_id: str) -> bool:
        """Remove variant from campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return False

        campaign.variants = [v for v in campaign.variants if v.id != variant_id]

        if len(campaign.variants) < 2:
            campaign.is_ab_test = False

        self._save(campaign)
        return True

    def select_variant(self, campaign: Campaign, recipient_email: str) -> Variant | None:
        """
        Select variant for recipient using consistent hashing

        Args:
            campaign: Campaign
            recipient_email: Recipient email

        Returns:
            Selected variant (or None if not A/B test)
        """
        if not campaign.is_ab_test or not campaign.variants:
            return None

        # Consistent hash for same recipient always gets same variant
        hash_key = f"{campaign.id}:{recipient_email}"
        hash_value = int(hashlib.md5(hash_key.encode()).hexdigest(), 16)

        # Calculate cumulative weights
        total_weight = sum(v.weight for v in campaign.variants)
        cumulative = 0
        target = (hash_value % 1000) / 1000 * total_weight

        for variant in campaign.variants:
            cumulative += variant.weight
            if cumulative >= target:
                return variant

        return campaign.variants[-1]

    def calculate_ab_results(self, campaign_id: str) -> dict[str, Any]:
        """
        Calculate A/B test results with statistical significance

        Returns:
            Results with winner and confidence
        """
        campaign = self.get(campaign_id)
        if not campaign or not campaign.is_ab_test:
            return {"error": "Not an A/B test campaign"}

        with self._connection() as conn:
            results = []
            for variant in campaign.variants:
                # Get variant metrics
                row = conn.execute("""
                    SELECT
                        COUNT(*) as sent,
                        SUM(CASE WHEN status IN ('delivered', 'opened', 'clicked') THEN 1 ELSE 0 END) as delivered,
                        SUM(CASE WHEN status IN ('opened', 'clicked') THEN 1 ELSE 0 END) as opened,
                        SUM(CASE WHEN status = 'clicked' THEN 1 ELSE 0 END) as clicked
                    FROM campaign_recipients
                    WHERE campaign_id = ? AND variant_id = ?
                """, (campaign_id, variant.id)).fetchone()

                variant.sent = row['sent'] or 0
                variant.delivered = row['delivered'] or 0
                variant.opened = row['opened'] or 0
                variant.clicked = row['clicked'] or 0

                results.append(variant.to_dict())

            # Determine winner
            winner = None
            if campaign.winner_criteria == "open_rate":
                max_rate = 0
                for r in results:
                    rate = r['metrics']['open_rate']
                    if rate > max_rate:
                        max_rate = rate
                        winner = r
            elif campaign.winner_criteria == "click_rate":
                max_rate = 0
                for r in results:
                    rate = r['metrics']['click_rate']
                    if rate > max_rate:
                        max_rate = rate
                        winner = r

            # Two-proportion z-test.  The old implementation manufactured a
            # confidence score from the percentage-point difference and did
            # not use sample size, which made small noisy samples look certain.
            confidence = 0.0
            is_significant = False
            if len(results) >= 2 and winner:
                sorted_results = sorted(
                    results,
                    key=lambda x: x['metrics'].get(campaign.winner_criteria, 0),
                    reverse=True,
                )
                top = sorted_results[0]
                runner_up = sorted_results[1]
                if campaign.winner_criteria == "click_rate":
                    success_a = top['metrics']['clicked']
                    total_a = top['metrics']['opened']
                    success_b = runner_up['metrics']['clicked']
                    total_b = runner_up['metrics']['opened']
                else:
                    success_a = top['metrics']['opened']
                    total_a = top['metrics']['delivered']
                    success_b = runner_up['metrics']['opened']
                    total_b = runner_up['metrics']['delivered']

                if total_a >= 30 and total_b >= 30:
                    p_a = success_a / total_a
                    p_b = success_b / total_b
                    pooled = (success_a + success_b) / (total_a + total_b)
                    standard_error = math.sqrt(
                        pooled * (1 - pooled) * (1 / total_a + 1 / total_b)
                    )
                    if standard_error > 0 and p_a > p_b:
                        z_score = (p_a - p_b) / standard_error
                        p_value = math.erfc(abs(z_score) / math.sqrt(2))
                        confidence = max(0.0, min(100.0, (1 - p_value) * 100))
                        is_significant = confidence >= 95.0

            return {
                "campaign_id": campaign_id,
                "variants": results,
                "winner": winner,
                "winner_criteria": campaign.winner_criteria,
                "confidence": round(confidence, 1),
                "is_significant": is_significant,
                "calculated_at": utc_iso()
            }

    # =========================================================================
    # Campaign Execution
    # =========================================================================

    def schedule(self, campaign_id: str, scheduled_at: str) -> Campaign | None:
        """Schedule campaign for sending"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.DRAFT:
            raise ValueError("Can only schedule draft campaigns")

        if not campaign.recipients:
            raise ValueError("Campaign has no recipients")

        campaign.status = CampaignStatus.SCHEDULED
        campaign.scheduled_at = scheduled_at
        campaign.updated_at = utc_iso()
        self._save(campaign)

        # Create recipient records
        self._create_recipient_records(campaign)

        logger.info(f"Scheduled campaign {campaign_id} for {scheduled_at}")
        return campaign

    def start(self, campaign_id: str) -> Campaign | None:
        """Start campaign (immediate send)"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status not in [CampaignStatus.DRAFT, CampaignStatus.SCHEDULED]:
            raise ValueError(f"Cannot start campaign in status: {campaign.status.value}")

        if not campaign.recipients:
            raise ValueError("Campaign has no recipients")

        campaign.status = CampaignStatus.RUNNING
        campaign.started_at = utc_iso()
        self._save(campaign)

        # Create recipient records if not already done
        self._create_recipient_records(campaign)

        # Enqueue emails for all recipients
        self._enqueue_campaign_emails(campaign)

        logger.info(f"Started campaign {campaign_id}")
        return campaign

    def _enqueue_campaign_emails(self, campaign: Campaign):
        """Enqueue emails for all campaign recipients"""
        from .queue import get_queue, JobPriority

        queue = get_queue()

        # Step 1: Fetch all pending recipients (close connection after)
        recipients_data = []
        with self._connection() as conn:
            rows = conn.execute("""
                SELECT email, variant_id FROM campaign_recipients
                WHERE campaign_id = ? AND status = 'pending'
            """, (campaign.id,)).fetchall()

            for row in rows:
                email = row['email']
                variant_id = row['variant_id']

                # Get variant-specific content if A/B testing
                subject = campaign.subject
                html_content = campaign.html_content
                from_email = campaign.from_email
                from_name = campaign.from_name

                if variant_id and campaign.variants:
                    for variant in campaign.variants:
                        if variant.id == variant_id:
                            if variant.type == VariantType.SUBJECT:
                                subject = variant.value
                            elif variant.type == VariantType.CONTENT:
                                html_content = variant.value
                            elif variant.type == VariantType.SENDER and variant.value:
                                if isinstance(variant.value, dict):
                                    from_email = variant.value.get("from_email") or from_email
                                    from_name = variant.value.get("from_name") or from_name
                                else:
                                    from_email = str(variant.value)
                            break

                recipients_data.append({
                    'email': email,
                    'subject': subject,
                    'html_content': html_content,
                    'from_email': from_email,
                    'from_name': from_name,
                })

        # Step 2: Enqueue each recipient and immediately record queued state
        # so partial failures (e.g. QueueFullError) never double-enqueue on resume.
        enqueued_count = 0
        for data in recipients_data:
            job = queue.enqueue(
                to=data['email'],
                subject=data['subject'],
                html=data['html_content'],
                text=campaign.text_content,
                from_email=data['from_email'],
                from_name=data['from_name'],
                reply_to=campaign.reply_to,
                track_clicks=campaign.track_clicks,
                track_opens=campaign.track_opens,
                client_reference=f"campaign:{campaign.id}:{data['email']}",
                priority=JobPriority.NORMAL.value
            )
            with self._connection() as conn:
                conn.execute("""
                    UPDATE campaign_recipients
                    SET job_id = ?, status = 'queued', queued_at = ?
                    WHERE campaign_id = ? AND email = ?
                """, (job.id, utc_iso(), campaign.id, data['email']))
                conn.commit()
            enqueued_count += 1

        logger.info(f"Enqueued {enqueued_count} emails for campaign {campaign.id}")

    def _create_recipient_records(self, campaign: Campaign):
        """Create recipient tracking records"""
        with self._connection() as conn:
            for email in campaign.recipients:
                variant = self.select_variant(campaign, email)
                variant_id = variant.id if variant else None

                try:
                    conn.execute("""
                        INSERT OR IGNORE INTO campaign_recipients (campaign_id, email, variant_id, status)
                        VALUES (?, ?, ?, 'pending')
                    """, (campaign.id, email, variant_id))
                except sqlite3.IntegrityError:
                    pass  # Already exists

            conn.execute("""
                UPDATE campaigns
                SET total_recipients = (
                    SELECT COUNT(*) FROM campaign_recipients WHERE campaign_id = ?
                )
                WHERE id = ?
            """, (campaign.id, campaign.id))
            conn.commit()

    def pause(self, campaign_id: str) -> Campaign | None:
        """Pause running campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.RUNNING:
            raise ValueError("Can only pause running campaigns")

        from .queue import get_queue
        get_queue().cancel_by_client_reference_prefix(
            f"campaign:{campaign_id}:", reason="campaign paused"
        )
        with self._connection() as conn:
            conn.execute("""
                UPDATE campaign_recipients
                SET status = 'pending', job_id = NULL
                WHERE campaign_id = ? AND status = 'queued'
            """, (campaign_id,))
            conn.commit()

        campaign.status = CampaignStatus.PAUSED
        campaign.updated_at = utc_iso()
        self._save(campaign)

        logger.info(f"Paused campaign {campaign_id}")
        return campaign

    def resume(self, campaign_id: str) -> Campaign | None:
        """Resume paused campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.PAUSED:
            raise ValueError("Can only resume paused campaigns")

        campaign.status = CampaignStatus.RUNNING
        campaign.updated_at = utc_iso()
        self._save(campaign)
        self._create_recipient_records(campaign)
        self._enqueue_campaign_emails(campaign)

        logger.info(f"Resumed campaign {campaign_id}")
        return campaign

    def complete(self, campaign_id: str):
        """Mark campaign as completed"""
        campaign = self.get(campaign_id)
        if campaign:
            campaign.status = CampaignStatus.COMPLETED
            campaign.completed_at = utc_iso()
            self._save(campaign)

    def cancel(self, campaign_id: str) -> Campaign | None:
        """Cancel campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        campaign.status = CampaignStatus.CANCELLED
        campaign.updated_at = utc_iso()
        from .queue import get_queue
        get_queue().cancel_by_client_reference_prefix(
            f"campaign:{campaign_id}:", reason="campaign cancelled"
        )
        with self._connection() as conn:
            conn.execute("""
                UPDATE campaign_recipients
                SET status = 'cancelled', cancelled_at = ?
                WHERE campaign_id = ? AND status IN ('pending', 'queued')
            """, (utc_iso(), campaign_id))
            conn.commit()
        self._save(campaign)

        logger.info(f"Cancelled campaign {campaign_id}")
        return campaign

    # =========================================================================
    # Metrics Update
    # =========================================================================

    def update_recipient_status(
        self,
        campaign_id: str,
        email: str,
        status: str,
        metadata: dict = None
    ):
        """Update a recipient through an allowlisted delivery state."""
        timestamp_fields = {
            "queued": "queued_at",
            "sent": "sent_at",
            "delivered": "delivered_at",
            "opened": "opened_at",
            "clicked": "clicked_at",
            "bounced": "bounced_at",
            "soft_bounced": "soft_bounced_at",
            "complained": "complained_at",
            "unsubscribed": "unsubscribed_at",
            "cancelled": "cancelled_at",
        }
        status_rank = {
            "pending": 0,
            "queued": 1,
            "sent": 2,
            "delivered": 3,
            "opened": 4,
            "clicked": 5,
            "soft_bounced": 6,
            "bounced": 7,
            "complained": 8,
            "unsubscribed": 8,
            "cancelled": 9,
        }
        if status not in timestamp_fields:
            raise ValueError(f"Unsupported recipient status: {status}")

        timestamp_field = timestamp_fields[status]
        now = utc_iso()
        with self._connection() as conn:
            row = conn.execute("""
                SELECT status FROM campaign_recipients
                WHERE campaign_id = ? AND email = ?
            """, (campaign_id, email)).fetchone()
            if not row:
                return False

            current_status = row["status"] or "pending"
            next_status = status if status_rank.get(status, 0) >= status_rank.get(current_status, 0) else current_status
            conn.execute(f"""
                UPDATE campaign_recipients
                SET status = ?, {timestamp_field} = ?, metadata = COALESCE(?, metadata)
                WHERE campaign_id = ? AND email = ?
            """, (
                next_status,
                now,
                json.dumps(metadata) if metadata else None,
                campaign_id,
                email,
            ))
            conn.commit()

        # Update campaign totals
        self._update_campaign_totals(campaign_id)
        return True

    def _update_campaign_totals(self, campaign_id: str):
        """Recalculate campaign totals"""
        with self._connection() as conn:
            row = conn.execute("""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN sent_at IS NOT NULL OR status IN ('sent', 'delivered', 'opened', 'clicked', 'bounced', 'soft_bounced', 'complained', 'unsubscribed') THEN 1 ELSE 0 END) as sent,
                    SUM(CASE WHEN delivered_at IS NOT NULL OR status IN ('delivered', 'opened', 'clicked') THEN 1 ELSE 0 END) as delivered,
                    SUM(CASE WHEN opened_at IS NOT NULL OR status IN ('opened', 'clicked') THEN 1 ELSE 0 END) as opened,
                    SUM(CASE WHEN clicked_at IS NOT NULL OR status = 'clicked' THEN 1 ELSE 0 END) as clicked,
                    SUM(CASE WHEN bounced_at IS NOT NULL OR status = 'bounced' THEN 1 ELSE 0 END) as bounced,
                    SUM(CASE WHEN soft_bounced_at IS NOT NULL OR status = 'soft_bounced' THEN 1 ELSE 0 END) as soft_bounced,
                    SUM(CASE WHEN complained_at IS NOT NULL OR status = 'complained' THEN 1 ELSE 0 END) as complained,
                    SUM(CASE WHEN unsubscribed_at IS NOT NULL OR status = 'unsubscribed' THEN 1 ELSE 0 END) as unsubscribed
                FROM campaign_recipients
                WHERE campaign_id = ?
            """, (campaign_id,)).fetchone()

            if row:
                conn.execute("""
                    UPDATE campaigns
                    SET total_sent = ?, total_delivered = ?, total_opened = ?,
                        total_clicked = ?, total_bounced = ?, total_soft_bounced = ?,
                        total_complained = ?, total_unsubscribed = ?, total_recipients = ?
                    WHERE id = ?
                """, (
                    row['sent'] or 0,
                    row['delivered'] or 0,
                    row['opened'] or 0,
                    row['clicked'] or 0,
                    row['bounced'] or 0,
                    row['soft_bounced'] or 0,
                    row['complained'] or 0,
                    row['unsubscribed'] or 0,
                    row['total'] or 0,
                    campaign_id
                ))
                conn.commit()


# =============================================================================
# Global Instance
# =============================================================================

_campaign_manager: CampaignManager | None = None


def get_campaign_manager() -> CampaignManager:
    """Get global campaign manager instance"""
    global _campaign_manager
    if _campaign_manager is None:
        _campaign_manager = CampaignManager()
    return _campaign_manager
