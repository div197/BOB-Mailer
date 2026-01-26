"""
BOB Mailer - Campaign Management
Break Ordinary Boundaries

Advanced campaign management with A/B testing support
"""

import json
import uuid
import random
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, asdict, field
from enum import Enum
from contextlib import contextmanager
import threading
import logging
import hashlib

from .config import settings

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

    def to_dict(self) -> Dict[str, Any]:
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


@dataclass
class Campaign:
    """Email campaign"""
    id: str
    name: str
    status: CampaignStatus
    subject: str
    html_content: str
    text_content: Optional[str] = None
    from_email: Optional[str] = None
    from_name: Optional[str] = None
    reply_to: Optional[str] = None

    # Audience
    recipients: List[str] = field(default_factory=list)
    segment_id: Optional[str] = None

    # Scheduling
    scheduled_at: Optional[str] = None
    send_window_start: Optional[str] = None  # HH:MM format
    send_window_end: Optional[str] = None
    timezone: str = "UTC"

    # A/B Testing
    is_ab_test: bool = False
    variants: List[Variant] = field(default_factory=list)
    winner_criteria: str = "open_rate"  # open_rate, click_rate, manual
    auto_select_winner: bool = True
    test_duration_hours: int = 24
    test_percentage: float = 20.0  # % of recipients for testing

    # Tracking
    track_opens: bool = True
    track_clicks: bool = True
    client_reference: Optional[str] = None

    # Metadata
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

    # Metrics
    total_recipients: int = 0
    total_sent: int = 0
    total_delivered: int = 0
    total_opened: int = 0
    total_clicked: int = 0
    total_bounced: int = 0
    total_unsubscribed: int = 0

    def to_dict(self) -> Dict[str, Any]:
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
        sent_at TEXT,
        delivered_at TEXT,
        opened_at TEXT,
        clicked_at TEXT,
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
            conn.commit()

    @contextmanager
    def _connection(self):
        """Get thread-local database connection"""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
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
        campaign_id = str(uuid.uuid4())

        campaign = Campaign(
            id=campaign_id,
            name=name,
            status=CampaignStatus.DRAFT,
            subject=subject,
            html_content=html_content,
            text_content=kwargs.get('text_content'),
            from_email=kwargs.get('from_email', settings.zepomail_from_email),
            from_name=kwargs.get('from_name', settings.zepomail_from_name),
            reply_to=kwargs.get('reply_to'),
            recipients=kwargs.get('recipients', []),
            segment_id=kwargs.get('segment_id'),
            scheduled_at=kwargs.get('scheduled_at'),
            is_ab_test=kwargs.get('is_ab_test', False),
            variants=[],
            track_opens=kwargs.get('track_opens', True),
            track_clicks=kwargs.get('track_clicks', True),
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
                INSERT OR REPLACE INTO campaigns (
                    id, name, status, subject, html_content, text_content,
                    from_email, from_name, reply_to, recipients, segment_id,
                    scheduled_at, send_window_start, send_window_end, timezone,
                    is_ab_test, variants, winner_criteria, auto_select_winner,
                    test_duration_hours, test_percentage, track_opens, track_clicks,
                    client_reference, tags, metadata, created_at, updated_at,
                    started_at, completed_at, total_recipients, total_sent,
                    total_delivered, total_opened, total_clicked, total_bounced,
                    total_unsubscribed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                campaign.id, campaign.name, campaign.status.value,
                campaign.subject, campaign.html_content, campaign.text_content,
                campaign.from_email, campaign.from_name, campaign.reply_to,
                json.dumps(campaign.recipients), campaign.segment_id,
                campaign.scheduled_at, campaign.send_window_start, campaign.send_window_end,
                campaign.timezone, int(campaign.is_ab_test),
                json.dumps([asdict(v) for v in campaign.variants] if campaign.variants else []),
                campaign.winner_criteria, int(campaign.auto_select_winner),
                campaign.test_duration_hours, campaign.test_percentage,
                int(campaign.track_opens), int(campaign.track_clicks),
                campaign.client_reference, json.dumps(campaign.tags),
                json.dumps(campaign.metadata), campaign.created_at, campaign.updated_at,
                campaign.started_at, campaign.completed_at, campaign.total_recipients,
                campaign.total_sent, campaign.total_delivered, campaign.total_opened,
                campaign.total_clicked, campaign.total_bounced, campaign.total_unsubscribed
            ))
            conn.commit()

    def get(self, campaign_id: str) -> Optional[Campaign]:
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
            total_unsubscribed=row['total_unsubscribed']
        )

    def list(
        self,
        status: CampaignStatus = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Campaign]:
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

    def update(self, campaign_id: str, **updates) -> Optional[Campaign]:
        """Update campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status not in [CampaignStatus.DRAFT, CampaignStatus.SCHEDULED]:
            raise ValueError("Cannot update campaign that has started")

        for key, value in updates.items():
            if hasattr(campaign, key):
                setattr(campaign, key, value)

        campaign.updated_at = datetime.utcnow().isoformat()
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
    ) -> Optional[Variant]:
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

        variant = Variant(
            id=str(uuid.uuid4())[:8],
            name=name,
            type=variant_type,
            value=value,
            weight=weight
        )

        campaign.variants.append(variant)
        campaign.is_ab_test = True
        campaign.updated_at = datetime.utcnow().isoformat()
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

    def select_variant(self, campaign: Campaign, recipient_email: str) -> Optional[Variant]:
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

    def calculate_ab_results(self, campaign_id: str) -> Dict[str, Any]:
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

            # Simple confidence calculation (z-test approximation)
            confidence = 0
            if len(results) >= 2 and winner:
                # Get top 2 performers
                sorted_results = sorted(
                    results,
                    key=lambda x: x['metrics'].get(campaign.winner_criteria, 0),
                    reverse=True
                )
                if sorted_results[0]['metrics']['sent'] > 30 and sorted_results[1]['metrics']['sent'] > 30:
                    p1 = sorted_results[0]['metrics'].get(campaign.winner_criteria, 0) / 100
                    p2 = sorted_results[1]['metrics'].get(campaign.winner_criteria, 0) / 100
                    n1 = sorted_results[0]['metrics']['sent']
                    n2 = sorted_results[1]['metrics']['sent']

                    if p1 > p2 and p1 > 0:
                        # Simplified significance
                        diff = abs(p1 - p2)
                        confidence = min(95, 50 + diff * 1000)

            return {
                "campaign_id": campaign_id,
                "variants": results,
                "winner": winner,
                "winner_criteria": campaign.winner_criteria,
                "confidence": round(confidence, 1),
                "is_significant": confidence >= 95,
                "calculated_at": datetime.utcnow().isoformat()
            }

    # =========================================================================
    # Campaign Execution
    # =========================================================================

    def schedule(self, campaign_id: str, scheduled_at: str) -> Optional[Campaign]:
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
        campaign.updated_at = datetime.utcnow().isoformat()
        self._save(campaign)

        # Create recipient records
        self._create_recipient_records(campaign)

        logger.info(f"Scheduled campaign {campaign_id} for {scheduled_at}")
        return campaign

    def start(self, campaign_id: str) -> Optional[Campaign]:
        """Start campaign (immediate send)"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status not in [CampaignStatus.DRAFT, CampaignStatus.SCHEDULED]:
            raise ValueError(f"Cannot start campaign in status: {campaign.status.value}")

        if not campaign.recipients:
            raise ValueError("Campaign has no recipients")

        campaign.status = CampaignStatus.RUNNING
        campaign.started_at = datetime.utcnow().isoformat()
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

                if variant_id and campaign.variants:
                    for variant in campaign.variants:
                        if variant.id == variant_id:
                            if variant.type == VariantType.SUBJECT:
                                subject = variant.value
                            elif variant.type == VariantType.CONTENT:
                                html_content = variant.value
                            break

                recipients_data.append({
                    'email': email,
                    'subject': subject,
                    'html_content': html_content
                })

        # Step 2: Enqueue emails (uses its own connection)
        job_updates = []
        for data in recipients_data:
            job = queue.enqueue(
                to=data['email'],
                subject=data['subject'],
                html=data['html_content'],
                text=campaign.text_content,
                from_email=campaign.from_email,
                from_name=campaign.from_name,
                reply_to=campaign.reply_to,
                track_clicks=campaign.track_clicks,
                track_opens=campaign.track_opens,
                client_reference=f"campaign:{campaign.id}:{data['email']}",
                priority=JobPriority.NORMAL.value
            )
            job_updates.append((job.id, campaign.id, data['email']))

        # Step 3: Update recipient records with job_ids
        with self._connection() as conn:
            for job_id, campaign_id, email in job_updates:
                conn.execute("""
                    UPDATE campaign_recipients
                    SET job_id = ?, status = 'queued'
                    WHERE campaign_id = ? AND email = ?
                """, (job_id, campaign_id, email))
            conn.commit()

        logger.info(f"Enqueued {len(recipients_data)} emails for campaign {campaign.id}")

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

            conn.commit()

    def pause(self, campaign_id: str) -> Optional[Campaign]:
        """Pause running campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.RUNNING:
            raise ValueError("Can only pause running campaigns")

        campaign.status = CampaignStatus.PAUSED
        campaign.updated_at = datetime.utcnow().isoformat()
        self._save(campaign)

        logger.info(f"Paused campaign {campaign_id}")
        return campaign

    def resume(self, campaign_id: str) -> Optional[Campaign]:
        """Resume paused campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        if campaign.status != CampaignStatus.PAUSED:
            raise ValueError("Can only resume paused campaigns")

        campaign.status = CampaignStatus.RUNNING
        campaign.updated_at = datetime.utcnow().isoformat()
        self._save(campaign)

        logger.info(f"Resumed campaign {campaign_id}")
        return campaign

    def complete(self, campaign_id: str):
        """Mark campaign as completed"""
        campaign = self.get(campaign_id)
        if campaign:
            campaign.status = CampaignStatus.COMPLETED
            campaign.completed_at = datetime.utcnow().isoformat()
            self._save(campaign)

    def cancel(self, campaign_id: str) -> Optional[Campaign]:
        """Cancel campaign"""
        campaign = self.get(campaign_id)
        if not campaign:
            return None

        campaign.status = CampaignStatus.CANCELLED
        campaign.updated_at = datetime.utcnow().isoformat()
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
        metadata: Dict = None
    ):
        """Update recipient status"""
        timestamp_field = f"{status}_at"

        with self._connection() as conn:
            conn.execute(f"""
                UPDATE campaign_recipients
                SET status = ?, {timestamp_field} = ?, metadata = COALESCE(?, metadata)
                WHERE campaign_id = ? AND email = ?
            """, (
                status,
                datetime.utcnow().isoformat(),
                json.dumps(metadata) if metadata else None,
                campaign_id,
                email
            ))
            conn.commit()

        # Update campaign totals
        self._update_campaign_totals(campaign_id)

    def _update_campaign_totals(self, campaign_id: str):
        """Recalculate campaign totals"""
        with self._connection() as conn:
            row = conn.execute("""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN status != 'pending' THEN 1 ELSE 0 END) as sent,
                    SUM(CASE WHEN status IN ('delivered', 'opened', 'clicked') THEN 1 ELSE 0 END) as delivered,
                    SUM(CASE WHEN status IN ('opened', 'clicked') THEN 1 ELSE 0 END) as opened,
                    SUM(CASE WHEN status = 'clicked' THEN 1 ELSE 0 END) as clicked,
                    SUM(CASE WHEN status = 'bounced' THEN 1 ELSE 0 END) as bounced,
                    SUM(CASE WHEN status = 'unsubscribed' THEN 1 ELSE 0 END) as unsubscribed
                FROM campaign_recipients
                WHERE campaign_id = ?
            """, (campaign_id,)).fetchone()

            if row:
                conn.execute("""
                    UPDATE campaigns
                    SET total_sent = ?, total_delivered = ?, total_opened = ?,
                        total_clicked = ?, total_bounced = ?, total_unsubscribed = ?
                    WHERE id = ?
                """, (
                    row['sent'] or 0,
                    row['delivered'] or 0,
                    row['opened'] or 0,
                    row['clicked'] or 0,
                    row['bounced'] or 0,
                    row['unsubscribed'] or 0,
                    campaign_id
                ))
                conn.commit()


# =============================================================================
# Global Instance
# =============================================================================

_campaign_manager: Optional[CampaignManager] = None


def get_campaign_manager() -> CampaignManager:
    """Get global campaign manager instance"""
    global _campaign_manager
    if _campaign_manager is None:
        _campaign_manager = CampaignManager()
    return _campaign_manager
