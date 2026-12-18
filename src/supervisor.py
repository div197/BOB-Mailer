"""
BOB Mailer - Unified Runtime Supervisor
Break Ordinary Boundaries

Runs the HTTP API, queue worker, and autonomous scheduler together under a
single signal-handled process for clean one-command execution and deployment.
"""

from __future__ import annotations

import logging
import signal
import threading
from typing import Any

from .api import BOBAPIServer
from .config import Settings, settings
from .database import get_database
from .providers import EmailProvider
from .queue import EmailQueue, get_queue
from .scheduler import Scheduler
from .worker import Worker

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_PLACEHOLDER_API_TOKENS = frozenset({"", "replace-with-a-long-random-token"})
_PLACEHOLDER_WEBHOOK_SECRETS = frozenset({"", "your_webhook_secret_here"})
_MIN_PROD_TOKEN_LENGTH = 24


def validate_deployment_config(
    host: str | None = None,
    config: Settings | None = None,
) -> list[str]:
    """Validate critical security settings before starting a reachable service.

    Returns a list of human-readable blocking configuration errors. An empty
    list means the runtime satisfies the safety baseline for the requested bind
    host and environment.
    """
    cfg = config or settings
    bind_host = (host if host is not None else cfg.api_host).strip().lower()
    is_public_bind = bind_host not in _LOOPBACK_HOSTS
    is_production = cfg.app_env.strip().lower() == "production"

    errors: list[str] = []

    if is_public_bind or is_production:
        token = cfg.api_auth_token.strip()
        if cfg.api_auth_required:
            if token in _PLACEHOLDER_API_TOKENS:
                errors.append(
                    "API_AUTH_TOKEN is missing or still set to the example placeholder. "
                    "Generate a random secret (>= 24 chars) before binding non-loopback or running in production."
                )
            elif len(token) < _MIN_PROD_TOKEN_LENGTH:
                errors.append(
                    f"API_AUTH_TOKEN must be at least {_MIN_PROD_TOKEN_LENGTH} characters "
                    "for non-loopback or production deployments."
                )

    if cfg.enable_webhooks and cfg.webhook_require_signature:
        secret = cfg.webhook_secret.strip()
        if secret in _PLACEHOLDER_WEBHOOK_SECRETS:
            errors.append(
                "ENABLE_WEBHOOKS is true with signature verification enabled, but "
                "WEBHOOK_SECRET is missing or still set to the example placeholder."
            )

    return errors


class BOBSupervisor:
    """Single-process supervisor coordinating API, Worker, and Scheduler."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        *,
        enable_worker: bool = True,
        enable_scheduler: bool = True,
        worker_poll_interval: float | None = None,
        worker_max_jobs_per_cycle: int | None = None,
        scheduler_tick_interval: float | None = None,
        queue: EmailQueue | None = None,
        mailer: EmailProvider | None = None,
        allow_insecure_dev: bool = False,
    ):
        self.host = settings.api_host if host is None else host
        self.port = settings.api_port if port is None else port
        self.enable_worker = enable_worker
        self.enable_scheduler = enable_scheduler
        self.worker_poll_interval = (
            settings.worker_poll_interval
            if worker_poll_interval is None
            else worker_poll_interval
        )
        self.worker_max_jobs_per_cycle = (
            settings.worker_max_jobs_per_cycle
            if worker_max_jobs_per_cycle is None
            else worker_max_jobs_per_cycle
        )
        self.scheduler_tick_interval = (
            float(settings.scheduler_check_interval)
            if scheduler_tick_interval is None
            else scheduler_tick_interval
        )
        self.allow_insecure_dev = allow_insecure_dev
        self._queue = queue
        self._mailer = mailer

        self.api_server: BOBAPIServer | None = None
        self.worker: Worker | None = None
        self.scheduler: Scheduler | None = None

        self._stop_event = threading.Event()
        self._running = False

    @property
    def bound_port(self) -> int:
        """Return the active bound HTTP port (useful when started with port=0)."""
        if self.api_server is not None:
            return self.api_server.port
        return self.port

    def start(self, blocking: bool = True) -> None:
        """Validate config, initialize storage, and start all enabled planes."""
        if not self.allow_insecure_dev:
            config_errors = validate_deployment_config(host=self.host)
            if config_errors:
                raise ValueError("; ".join(config_errors))

        if settings.app_env.strip().lower() == "production" and settings.debug:
            logger.warning("DEBUG=True is enabled while APP_ENV=production")

        # Initialize SQLite WAL schema once before background threads start.
        get_database()

        self._stop_event.clear()
        self._running = True

        if self.enable_worker:
            queue = self._queue or get_queue()
            self.worker = Worker(
                queue=queue,
                mailer=self._mailer,
                poll_interval=self.worker_poll_interval,
                max_jobs_per_cycle=self.worker_max_jobs_per_cycle,
            )
            self.worker.start_background()

        if self.enable_scheduler:
            self.scheduler = Scheduler(tick_interval=self.scheduler_tick_interval)
            self.scheduler.start(blocking=False)

        self.api_server = BOBAPIServer(host=self.host, port=self.port)
        self.api_server.start(blocking=False)
        self.port = self.api_server.port

        logger.info(
            "BOB Supervisor online on http://%s:%s (worker=%s, scheduler=%s)",
            self.host,
            self.port,
            self.enable_worker,
            self.enable_scheduler,
        )

        if blocking:
            self._wait_for_shutdown()

    def _wait_for_shutdown(self) -> None:
        """Wait until SIGINT, SIGTERM, or stop() triggers graceful teardown."""
        previous_handlers: dict[int, Any] = {}
        if threading.current_thread() is threading.main_thread():
            def _handle_signal(signum, frame):
                logger.info("Supervisor received signal %s; initiating graceful shutdown", signum)
                self._stop_event.set()

            for sig in (signal.SIGINT, signal.SIGTERM):
                previous_handlers[sig] = signal.signal(sig, _handle_signal)

        try:
            while not self._stop_event.is_set():
                self._stop_event.wait(timeout=0.5)
        except KeyboardInterrupt:
            logger.info("Supervisor interrupted; initiating graceful shutdown")
        finally:
            for sig, handler in previous_handlers.items():
                signal.signal(sig, handler)
            self.stop()

    def stop(self) -> None:
        """Gracefully stop scheduler, worker, and API server."""
        self._stop_event.set()
        if not self._running:
            return
        self._running = False

        if self.scheduler is not None:
            try:
                self.scheduler.stop()
            except Exception:
                logger.exception("Error stopping scheduler")

        if self.worker is not None:
            try:
                self.worker.stop()
            except Exception:
                logger.exception("Error stopping worker")

        if self.api_server is not None:
            try:
                self.api_server.stop()
            except Exception:
                logger.exception("Error stopping API server")

        logger.info("BOB Supervisor stopped cleanly")

    def status(self) -> dict[str, Any]:
        """Return runtime status of supervised components."""
        return {
            "running": self._running,
            "host": self.host,
            "port": self.bound_port,
            "worker_running": bool(self.worker and self.worker.is_running()),
            "scheduler_running": bool(self.scheduler and self.scheduler._running),
        }


__all__ = ["BOBSupervisor", "validate_deployment_config"]
