"""
BOB Mailer - Autonomous Scheduler
Break Ordinary Boundaries

Autonomous scheduler for:
- Scheduled campaign execution
- Periodic cleanup tasks
- Health monitoring
- Self-healing operations
"""

import time
import threading
import logging
from datetime import datetime, timedelta
from typing import Any
from collections.abc import Callable
from dataclasses import dataclass
import signal

from .config import settings
from .time_utils import parse_datetime, utc_iso, utc_now

logger = logging.getLogger(__name__)


@dataclass
class ScheduledTask:
    """A scheduled task"""
    name: str
    interval_seconds: int
    callback: Callable
    last_run: datetime | None = None
    enabled: bool = True
    run_on_start: bool = False


class Scheduler:
    """
    BOB Mailer Autonomous Scheduler
    Break Ordinary Boundaries

    Handles all automated background tasks:
    - Campaign scheduling and auto-start
    - Job cleanup
    - Health checks
    - Self-healing operations
    - Bounce processing
    """

    def __init__(self, tick_interval: float = 10.0):
        """
        Initialize scheduler

        Args:
            tick_interval: How often to check for tasks (seconds)
        """
        self.tick_interval = tick_interval
        self._tasks: list[ScheduledTask] = []
        self._running = False
        self._thread: threading.Thread | None = None
        self._start_time: datetime | None = None

        # Register default autonomous tasks
        self._register_default_tasks()

        logger.info("BOB Scheduler initialized")

    def _register_default_tasks(self):
        """Register default autonomous tasks"""

        # Check for scheduled campaigns every minute
        self.add_task(
            name="campaign_scheduler",
            interval_seconds=60,
            callback=self._task_check_scheduled_campaigns,
            run_on_start=True
        )

        # Check for completed campaigns every 5 minutes
        self.add_task(
            name="campaign_completion",
            interval_seconds=300,
            callback=self._task_check_campaign_completion
        )

        # Clean up old jobs daily (check every hour)
        self.add_task(
            name="job_cleanup",
            interval_seconds=3600,
            callback=self._task_cleanup_old_jobs
        )

        # Process bounces every 5 minutes
        self.add_task(
            name="bounce_processor",
            interval_seconds=300,
            callback=self._task_process_bounces
        )

        # Health check every minute
        self.add_task(
            name="health_monitor",
            interval_seconds=60,
            callback=self._task_health_check
        )

        # Retry stale jobs every 2 minutes
        self.add_task(
            name="stale_job_recovery",
            interval_seconds=120,
            callback=self._task_recover_stale_jobs
        )

        # Drain durable webhook callback outbox every 30 seconds
        self.add_task(
            name="webhook_outbox_processor",
            interval_seconds=30,
            callback=self._task_process_webhook_outbox
        )

    # =========================================================================
    # Task Management
    # =========================================================================

    def add_task(
        self,
        name: str,
        interval_seconds: int,
        callback: Callable,
        enabled: bool = True,
        run_on_start: bool = False
    ):
        """Add a scheduled task"""
        task = ScheduledTask(
            name=name,
            interval_seconds=interval_seconds,
            callback=callback,
            enabled=enabled,
            run_on_start=run_on_start
        )
        self._tasks.append(task)
        logger.debug(f"Registered task: {name} (every {interval_seconds}s)")

    def remove_task(self, name: str):
        """Remove a task by name"""
        self._tasks = [t for t in self._tasks if t.name != name]

    def enable_task(self, name: str):
        """Enable a task"""
        for task in self._tasks:
            if task.name == name:
                task.enabled = True
                break

    def disable_task(self, name: str):
        """Disable a task"""
        for task in self._tasks:
            if task.name == name:
                task.enabled = False
                break

    # =========================================================================
    # Scheduler Control
    # =========================================================================

    def start(self, blocking: bool = True):
        """Start the scheduler"""
        self._setup_signals()
        self._running = True
        self._start_time = utc_now()

        logger.info("BOB Scheduler started - Autonomous mode active")

        # Run startup tasks; anchor non-startup tasks to now so they wait
        # their configured interval instead of firing immediately on tick 1.
        for task in self._tasks:
            if not task.enabled:
                continue
            if task.run_on_start:
                self._run_task(task)
            elif task.last_run is None:
                task.last_run = self._start_time

        if blocking:
            self._run_loop()
        else:
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()

    def stop(self):
        """Stop the scheduler"""
        logger.info("Scheduler stopping...")
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def _setup_signals(self):
        """Setup signal handlers"""
        if threading.current_thread() is not threading.main_thread():
            return

        def handle_signal(signum, frame):
            logger.info(f"Signal {signum} received")
            self._running = False

        try:
            signal.signal(signal.SIGINT, handle_signal)
            signal.signal(signal.SIGTERM, handle_signal)
        except Exception:
            pass  # Signals may not work in all contexts

    def _run_loop(self):
        """Main scheduler loop"""
        while self._running:
            try:
                now = utc_now()

                for task in self._tasks:
                    if not task.enabled:
                        continue

                    # Check if task should run
                    should_run = False
                    if task.last_run is None:
                        should_run = True
                    else:
                        elapsed = (now - task.last_run).total_seconds()
                        if elapsed >= task.interval_seconds:
                            should_run = True

                    if should_run:
                        self._run_task(task)

                time.sleep(self.tick_interval)

            except Exception as e:
                logger.error(f"Scheduler loop error: {e}")
                time.sleep(self.tick_interval)

    def _run_task(self, task: ScheduledTask):
        """Execute a task"""
        try:
            logger.debug(f"Running task: {task.name}")
            task.callback()
            task.last_run = utc_now()
        except Exception as e:
            logger.error(f"Task {task.name} failed: {e}")

    # =========================================================================
    # Autonomous Tasks
    # =========================================================================

    def _task_check_scheduled_campaigns(self):
        """Check and start scheduled campaigns"""
        try:
            from .campaigns import get_campaign_manager, CampaignStatus

            manager = get_campaign_manager()
            now = utc_now()

            # Get all scheduled campaigns
            campaigns = manager.list(status=CampaignStatus.SCHEDULED, limit=100)

            for campaign in campaigns:
                if campaign.scheduled_at:
                    scheduled_time = parse_datetime(campaign.scheduled_at)
                    if scheduled_time and scheduled_time <= now:
                        logger.info(f"Auto-starting scheduled campaign: {campaign.id}")
                        try:
                            manager.start(campaign.id)
                        except Exception as e:
                            logger.error(f"Failed to start campaign {campaign.id}: {e}")

        except Exception as e:
            logger.error(f"Campaign scheduler error: {e}")

    def _task_check_campaign_completion(self):
        """Check for campaigns that should be marked complete"""
        try:
            from .campaigns import get_campaign_manager, CampaignStatus

            manager = get_campaign_manager()

            # Get running campaigns
            campaigns = manager.list(status=CampaignStatus.RUNNING, limit=100)

            for campaign in campaigns:
                # Check if all recipients have been processed
                with manager._connection() as conn:
                    row = conn.execute("""
                        SELECT
                            COUNT(*) as total,
                            SUM(CASE WHEN status NOT IN ('pending', 'queued', 'processing', 'retrying') THEN 1 ELSE 0 END) as processed
                        FROM campaign_recipients
                        WHERE campaign_id = ?
                    """, (campaign.id,)).fetchone()

                    total = row['total'] or 0
                    processed = row['processed'] or 0

                    if total > 0 and processed >= total:
                        logger.info(f"Auto-completing campaign: {campaign.id}")
                        manager.complete(campaign.id)

        except Exception as e:
            logger.error(f"Campaign completion check error: {e}")

    def _task_cleanup_old_jobs(self):
        """Clean up old completed jobs"""
        try:
            from .queue import get_queue

            queue = get_queue()
            days = getattr(settings, 'job_retention_days', 30)

            count = queue.cleanup(days=days)
            if count > 0:
                logger.info(f"Cleaned up {count} old jobs")

        except Exception as e:
            logger.error(f"Job cleanup error: {e}")

    def _task_process_bounces(self):
        """Process bounced emails and update suppression list"""
        try:
            from .database import get_database

            db = get_database()

            # Find hard bounces that need processing
            with db.connection() as conn:
                # Check if suppression table exists
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS email_suppressions (
                        email TEXT PRIMARY KEY,
                        reason TEXT,
                        source TEXT,
                        created_at TEXT
                    )
                """)

                # Get recent hard bounces from the analytics event store. Soft
                # bounces are temporary and must not suppress a recipient.
                cutoff = utc_iso(utc_now() - timedelta(days=1))
                rows = conn.execute("""
                    SELECT DISTINCT LOWER(TRIM(recipient)) AS recipient
                    FROM analytics_events
                    WHERE event_type = 'bounced'
                    AND timestamp > ?
                    AND recipient IS NOT NULL
                    AND LOWER(TRIM(recipient)) NOT IN (SELECT LOWER(email) FROM email_suppressions)
                """, (cutoff,)).fetchall()

                for row in rows:
                    email = (row['recipient'] if isinstance(row, dict) else row[0]).strip().lower()
                    if not email:
                        continue
                    conn.execute("""
                        INSERT OR IGNORE INTO email_suppressions (email, reason, source, created_at)
                        VALUES (?, 'hard_bounce', 'auto', ?)
                    """, (email, utc_iso()))

                conn.commit()

                if rows:
                    logger.info(f"Added {len(rows)} emails to suppression list")

        except Exception as e:
            logger.error(f"Bounce processing error: {e}")

    def _task_health_check(self):
        """Periodic health check and alerting"""
        try:
            from .health import get_health_monitor, HealthStatus

            monitor = get_health_monitor()
            health = monitor.check_health(detailed=False)

            if health.status == HealthStatus.UNHEALTHY:
                logger.warning(f"System health: UNHEALTHY - {len([c for c in health.components if c.status != HealthStatus.HEALTHY])} components degraded")
            elif health.status == HealthStatus.DEGRADED:
                logger.warning("System health: DEGRADED")

        except Exception as e:
            logger.error(f"Health check error: {e}")

    def _task_recover_stale_jobs(self):
        """Recover jobs stuck in processing state"""
        try:
            from .queue import get_queue

            queue = get_queue()

            now = utc_now()
            recovered = queue.jobs.recover_stale_jobs(
                stale_before=now - timedelta(seconds=settings.worker_lease_seconds),
                lease_cutoff=now,
            )
            if recovered:
                logger.warning("Recovered %s stale jobs", recovered)

        except Exception as e:
            logger.error(f"Stale job recovery error: {e}")

    def _task_process_webhook_outbox(self):
        """Retry durable webhook callbacks that previously failed."""
        try:
            from .webhooks import get_webhook_handler

            result = get_webhook_handler().process_outbox(limit=50)
            if result.get("processed", 0) > 0:
                logger.info("Webhook outbox processed: %s", result)
        except Exception as e:
            logger.error(f"Webhook outbox processing error: {e}")

    # =========================================================================
    # Stats
    # =========================================================================

    def stats(self) -> dict[str, Any]:
        """Get scheduler statistics"""
        uptime = None
        if self._start_time:
            uptime = (utc_now() - self._start_time).total_seconds()

        return {
            "running": self._running,
            "uptime_seconds": uptime,
            "tasks": [
                {
                    "name": t.name,
                    "enabled": t.enabled,
                    "interval_seconds": t.interval_seconds,
                    "last_run": t.last_run.isoformat() if t.last_run else None
                }
                for t in self._tasks
            ]
        }


# =============================================================================
# Global Instance
# =============================================================================

_scheduler: Scheduler | None = None


def get_scheduler() -> Scheduler:
    """Get global scheduler instance"""
    global _scheduler
    if _scheduler is None:
        _scheduler = Scheduler()
    return _scheduler


def start_scheduler(blocking: bool = True):
    """Start the global scheduler"""
    scheduler = get_scheduler()
    scheduler.start(blocking=blocking)


# =============================================================================
# CLI
# =============================================================================

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    print("=" * 60)
    print("BOB Mailer Scheduler - Break Ordinary Boundaries")
    print("Autonomous Mode Active")
    print("=" * 60)

    scheduler = Scheduler()
    scheduler.start()
