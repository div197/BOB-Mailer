"""
BOB Mailer - Worker
Break Ordinary Boundaries

Background worker for processing email queue
"""

import time
import signal
import threading
import logging
import uuid
from collections.abc import Callable
from datetime import datetime

from .providers import EmailProvider, get_provider
from .queue import get_queue, EmailQueue
from .database import EmailJob
from .time_utils import utc_now

logger = logging.getLogger(__name__)


class Worker:
    """
    BOB Mailer Worker
    Break Ordinary Boundaries

    Background worker that processes emails from the queue.

    Features:
    - Graceful shutdown on SIGINT/SIGTERM
    - Configurable polling interval
    - Automatic retries via queue
    - Event callbacks

    Example:
        worker = Worker()
        worker.start()  # Blocking
        # or
        worker.start_background()  # Non-blocking
    """

    def __init__(
        self,
        queue: EmailQueue | None = None,
        mailer: EmailProvider | None = None,
        poll_interval: float = 1.0,
        max_jobs_per_cycle: int = 10
    ):
        """
        Initialize worker

        Args:
            queue: Email queue (uses global if None)
            mailer: EmailProvider instance (creates the configured provider if None)
            poll_interval: Seconds between queue checks
            max_jobs_per_cycle: Max jobs to process per cycle
        """
        self.queue = queue or get_queue()
        self.mailer = mailer
        self.poll_interval = poll_interval
        self.max_jobs_per_cycle = max_jobs_per_cycle
        self.worker_id = f"worker-{uuid.uuid4()}"

        self._running = False
        self._thread: threading.Thread | None = None
        self._jobs_processed = 0
        self._jobs_failed = 0
        self._start_time: datetime | None = None

        # Callbacks
        self._on_job_complete: Callable | None = None
        self._on_job_error: Callable | None = None

    def start(self):
        """
        Start worker (blocking)

        Processes queue until stopped via stop() or SIGINT/SIGTERM.
        """
        self._setup_signals()
        self._running = True
        self._start_time = utc_now()

        # Lazy init mailer
        if self.mailer is None:
            self.mailer = get_provider()

        logger.info("BOB Worker started - Break Ordinary Boundaries")
        logger.info(f"Poll interval: {self.poll_interval}s, Max jobs/cycle: {self.max_jobs_per_cycle}")

        try:
            self._run_loop()
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
        finally:
            self._running = False
            logger.info(f"Worker stopped. Processed: {self._jobs_processed}, Failed: {self._jobs_failed}")

    def start_background(self) -> threading.Thread:
        """
        Start worker in background thread

        Returns:
            Thread object
        """
        self._thread = threading.Thread(target=self.start, daemon=True)
        self._thread.start()
        return self._thread

    def stop(self):
        """Stop worker gracefully"""
        logger.info("Stop requested...")
        self._running = False

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def is_running(self) -> bool:
        """Check if worker is running"""
        return self._running

    def stats(self) -> dict:
        """Get worker statistics"""
        uptime = None
        if self._start_time:
            uptime = (utc_now() - self._start_time).total_seconds()

        return {
            "running": self._running,
            "jobs_processed": self._jobs_processed,
            "jobs_failed": self._jobs_failed,
            "uptime_seconds": uptime,
            "poll_interval": self.poll_interval,
            "queue_stats": self.queue.stats()
        }

    def on_complete(self, callback: Callable[[EmailJob, dict], None]):
        """Register callback for successful jobs"""
        self._on_job_complete = callback

    def on_error(self, callback: Callable[[EmailJob, str], None]):
        """Register callback for failed jobs"""
        self._on_job_error = callback

    def _setup_signals(self):
        """Setup signal handlers for graceful shutdown"""
        # Python only permits signal handler installation in the main thread.
        # Background workers must still be stoppable through stop().
        if threading.current_thread() is not threading.main_thread():
            return

        def handle_signal(signum, frame):
            logger.info(f"Signal {signum} received, stopping...")
            self._running = False

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

    def _run_loop(self):
        """Main processing loop"""
        while self._running:
            try:
                jobs_this_cycle = 0

                # Process jobs up to max per cycle
                while jobs_this_cycle < self.max_jobs_per_cycle:
                    job = self.queue.dequeue(worker_id=self.worker_id)

                    if job is None:
                        break  # Queue empty or rate limited

                    self._process_job(job)
                    jobs_this_cycle += 1

                # Sleep between cycles
                if self._running:
                    time.sleep(self.poll_interval)

            except Exception as e:
                logger.error(f"Worker loop error: {e}")
                time.sleep(self.poll_interval)

    def _check_suppression(self, emails: list) -> list:
        """Check if any emails are in suppression list, return non-suppressed ones"""
        try:
            from .database import get_database
            db = get_database()

            with db.connection() as conn:
                # Check if suppression table exists
                cursor = conn.execute("""
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name='email_suppressions'
                """)
                if not cursor.fetchone():
                    return emails  # Table doesn't exist, allow all

                # Filter out suppressed emails
                non_suppressed = []
                for email in emails:
                    cursor = conn.execute(
                        "SELECT email FROM email_suppressions WHERE email = ?",
                        (email.lower(),)
                    )
                    if not cursor.fetchone():
                        non_suppressed.append(email)
                    else:
                        logger.info(f"Skipping suppressed email: {email}")

                return non_suppressed
        except Exception as e:
            logger.warning(f"Suppression check failed: {e}, allowing all")
            return emails

    def _process_job(self, job: EmailJob):
        """Process single job"""
        logger.info(f"Processing job {job.id[:8]} -> {job.to}")

        try:
            # Check suppression list
            recipients = self._check_suppression(job.to)
            if not recipients:
                # All recipients suppressed
                logger.info(f"Job {job.id[:8]} - all recipients suppressed, skipping")
                self.queue.complete(job, result={'success': True, 'message': 'All recipients suppressed'})
                return

            # Send email (with filtered recipients)
            result = self.mailer.send(
                to=recipients,
                subject=job.subject,
                html=job.html,
                text=job.text,
                from_email=job.from_email,
                from_name=job.from_name,
                cc=job.cc,
                bcc=job.bcc,
                reply_to=job.reply_to,
                track_clicks=job.track_clicks,
                track_opens=job.track_opens,
                client_reference=job.client_reference or job.id,
                attachments=job.attachments
            )

            if result['success']:
                self.queue.complete(job, result=result, request_id=result.get('request_id'))
                self._jobs_processed += 1

                # Provider webhooks are not guaranteed to include a sent
                # event, so record the accepted send locally as well.
                try:
                    from .analytics import get_analytics
                    analytics = get_analytics()
                    for recipient in recipients:
                        analytics.track_sent(job.id, recipient)
                except Exception as analytics_error:
                    logger.warning(f"Analytics tracking failed for {job.id[:8]}: {analytics_error}")

                if self._on_job_complete:
                    self._on_job_complete(job, result)
            else:
                error_msg = result.get('message', 'Unknown error')
                self.queue.fail(job, error_msg)
                self._jobs_failed += 1

                if self._on_job_error:
                    self._on_job_error(job, error_msg)

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Job {job.id[:8]} exception: {error_msg}")
            self.queue.fail(job, error_msg)
            self._jobs_failed += 1

            if self._on_job_error:
                self._on_job_error(job, error_msg)


def run_worker(**kwargs):
    """Convenience function to run worker"""
    worker = Worker(**kwargs)
    worker.start()


# CLI
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="BOB Mailer Worker")
    parser.add_argument("--interval", type=float, default=1.0, help="Poll interval in seconds")
    parser.add_argument("--max-jobs", type=int, default=10, help="Max jobs per cycle")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    print("=" * 60)
    print("BOB Mailer Worker - Break Ordinary Boundaries")
    print("=" * 60)

    worker = Worker(
        poll_interval=args.interval,
        max_jobs_per_cycle=args.max_jobs
    )
    worker.start()
