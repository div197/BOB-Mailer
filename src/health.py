"""
BOB Mailer - Health Check & Monitoring
Break Ordinary Boundaries

Comprehensive system health monitoring
"""

import time
import socket
import logging
import re
from urllib.parse import urlparse
from typing import Any
from dataclasses import dataclass
from enum import Enum
import threading
import platform

# Optional psutil import for system metrics
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    psutil = None
    HAS_PSUTIL = False

from .config import settings
from .time_utils import utc_iso

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health status levels"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class ComponentHealth:
    """Health status for a component"""
    name: str
    status: HealthStatus
    message: str = ""
    latency_ms: float = 0.0
    details: dict[str, Any] | None = None
    last_check: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "latency_ms": round(self.latency_ms, 2),
            "details": self.details or {},
            "last_check": self.last_check
        }


@dataclass
class SystemHealth:
    """Overall system health report"""
    status: HealthStatus
    version: str
    uptime_seconds: float
    timestamp: str
    components: list[ComponentHealth]
    system: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "version": self.version,
            "uptime_seconds": round(self.uptime_seconds, 2),
            "timestamp": self.timestamp,
            "components": [c.to_dict() for c in self.components],
            "system": self.system
        }


class HealthMonitor:
    """
    BOB Mailer Health Monitor
    Break Ordinary Boundaries

    Monitors system health including:
    - Database connectivity
    - API availability
    - Queue status
    - System resources
    - Worker status
    """

    def __init__(self):
        self._start_time = time.time()
        self._last_check: SystemHealth | None = None
        self._check_lock = threading.Lock()
        self._alerts: list[dict[str, Any]] = []
        logger.info("BOB Health Monitor initialized")

    @property
    def uptime(self) -> float:
        """Get system uptime in seconds"""
        return time.time() - self._start_time

    # =========================================================================
    # Component Health Checks
    # =========================================================================

    def check_database(self) -> ComponentHealth:
        """Check database health"""
        start = time.time()
        try:
            from .database import get_database
            db = get_database()

            # Test query
            with db.connection() as conn:
                conn.execute("SELECT 1").fetchone()

            latency = (time.time() - start) * 1000

            return ComponentHealth(
                name="database",
                status=HealthStatus.HEALTHY,
                message="SQLite database operational",
                latency_ms=latency,
                details={
                    "path": db.db_path,
                    "wal_mode": True,
                    "schema_version": db.schema_version(),
                },
                last_check=utc_iso()
            )
        except Exception as e:
            return ComponentHealth(
                name="database",
                status=HealthStatus.UNHEALTHY,
                message=f"Database error: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )

    def check_api(self) -> ComponentHealth:
        """Check the configured provider without performing a live send."""
        start = time.time()

        try:
            from .providers import get_provider

            provider = get_provider()
            readiness = provider.test_connection()
            if not readiness.get("success", True):
                return ComponentHealth(
                    name="api",
                    status=HealthStatus.UNHEALTHY,
                    message="Provider configuration is not ready",
                    details={"provider": settings.email_provider},
                    last_check=utc_iso(),
                )

            endpoint = readiness.get("api_url") or readiness.get("endpoint")
            api_host = urlparse(endpoint).hostname if endpoint else None
            if api_host and api_host not in ("127.0.0.1", "localhost", "::1"):
                dns_error: list[Exception] = []

                def _resolve():
                    try:
                        socket.gethostbyname(api_host)
                    except Exception as exc:
                        dns_error.append(exc)

                probe = threading.Thread(target=_resolve, daemon=True)
                probe.start()
                probe.join(timeout=2.0)
                if probe.is_alive():
                    return ComponentHealth(
                        name="api",
                        status=HealthStatus.DEGRADED,
                        message=f"Provider DNS lookup timed out for {api_host}",
                        latency_ms=(time.time() - start) * 1000,
                        details={"provider": settings.email_provider, "endpoint": endpoint},
                        last_check=utc_iso(),
                    )
                if dns_error:
                    raise dns_error[0]

            latency = (time.time() - start) * 1000

            return ComponentHealth(
                name="api",
                status=HealthStatus.HEALTHY,
                message=f"{settings.email_provider} provider is configured (live send not tested)",
                latency_ms=latency,
                details={
                    "provider": settings.email_provider,
                    "endpoint": endpoint,
                    "api_key_set": readiness.get("api_key_set"),
                },
                last_check=utc_iso()
            )
        except socket.gaierror as e:
            return ComponentHealth(
                name="api",
                status=HealthStatus.UNHEALTHY,
                message=f"API DNS resolution failed: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )
        except ValueError:
            return ComponentHealth(
                name="api",
                status=HealthStatus.UNHEALTHY,
                message="Provider configuration is not ready",
                details={"provider": settings.email_provider},
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso(),
            )
        except Exception as e:
            return ComponentHealth(
                name="api",
                status=HealthStatus.DEGRADED,
                message=f"API check warning: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )

    def check_queue(self) -> ComponentHealth:
        """Check queue health"""
        start = time.time()
        try:
            from .queue import get_queue
            queue = get_queue()
            stats = queue.stats()

            total = stats.get('total_jobs', 0)
            pending = stats.get('by_status', {}).get('pending', 0)
            failed = stats.get('by_status', {}).get('failed', 0)

            # Determine health based on queue state
            status = HealthStatus.HEALTHY
            message = "Queue operational"

            if pending > settings.max_queue_size * 0.9:
                status = HealthStatus.DEGRADED
                message = f"Queue nearly full ({pending}/{settings.max_queue_size})"

            if failed > 100:
                status = HealthStatus.DEGRADED
                message = f"High failure count ({failed} failed jobs)"

            latency = (time.time() - start) * 1000

            return ComponentHealth(
                name="queue",
                status=status,
                message=message,
                latency_ms=latency,
                details={
                    "total_jobs": total,
                    "pending": pending,
                    "failed": failed,
                    "max_size": settings.max_queue_size
                },
                last_check=utc_iso()
            )
        except Exception as e:
            return ComponentHealth(
                name="queue",
                status=HealthStatus.UNHEALTHY,
                message=f"Queue error: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )

    def check_rate_limiter(self) -> ComponentHealth:
        """Check rate limiter status"""
        start = time.time()
        try:
            from .database import get_rate_limiter
            limiter = get_rate_limiter()

            # Check if we're being rate limited (use per-second limit for quick check)
            can_send = limiter.peek("second", settings.rate_limit_per_second)

            latency = (time.time() - start) * 1000

            return ComponentHealth(
                name="rate_limiter",
                status=HealthStatus.HEALTHY if can_send else HealthStatus.DEGRADED,
                message="Rate limiter operational" if can_send else "Rate limit active",
                latency_ms=latency,
                details={
                    "per_second": settings.rate_limit_per_second,
                    "per_minute": settings.rate_limit_per_minute,
                    "per_hour": settings.rate_limit_per_hour
                },
                last_check=utc_iso()
            )
        except Exception as e:
            return ComponentHealth(
                name="rate_limiter",
                status=HealthStatus.DEGRADED,
                message=f"Rate limiter warning: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )

    def check_templates(self) -> ComponentHealth:
        """Check template system"""
        start = time.time()
        try:
            from .templates import TemplateManager
            tm = TemplateManager(auto_create_defaults=False)

            # List templates
            templates = tm.list_templates()

            latency = (time.time() - start) * 1000

            return ComponentHealth(
                name="templates",
                status=HealthStatus.HEALTHY,
                message=f"{len(templates)} templates available",
                latency_ms=latency,
                details={
                    "template_dir": str(tm.template_dir),
                    "templates": templates[:10]  # First 10
                },
                last_check=utc_iso()
            )
        except Exception as e:
            return ComponentHealth(
                name="templates",
                status=HealthStatus.DEGRADED,
                message=f"Template warning: {str(e)}",
                latency_ms=(time.time() - start) * 1000,
                last_check=utc_iso()
            )

    # =========================================================================
    # System Resources
    # =========================================================================

    def get_system_info(self) -> dict[str, Any]:
        """Get system resource information"""
        import os

        base_info = {
            "platform": platform.system(),
            "python_version": platform.python_version(),
            "hostname": socket.gethostname(),
            "pid": os.getpid()
        }

        if not HAS_PSUTIL:
            base_info["note"] = "Install psutil for detailed system metrics"
            return base_info

        try:
            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')

            return {
                **base_info,
                "cpu": {
                    "cores": psutil.cpu_count(),
                    "usage_percent": cpu_percent
                },
                "memory": {
                    "total_gb": round(memory.total / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "usage_percent": memory.percent
                },
                "disk": {
                    "total_gb": round(disk.total / (1024**3), 2),
                    "free_gb": round(disk.free / (1024**3), 2),
                    "usage_percent": round(disk.percent, 1)
                },
                "process": {
                    "pid": psutil.Process().pid,
                    "memory_mb": round(psutil.Process().memory_info().rss / (1024**2), 2)
                }
            }
        except Exception as e:
            logger.warning(f"Could not get system info: {e}")
            base_info["error"] = str(e)
            return base_info

    # =========================================================================
    # Health Check Aggregation
    # =========================================================================

    def check_health(self, detailed: bool = False) -> SystemHealth:
        """
        Perform comprehensive health check

        Args:
            detailed: Include detailed system information

        Returns:
            SystemHealth report
        """
        with self._check_lock:
            from . import __version__

            # Run all checks
            components = [
                self.check_database(),
                self.check_api(),
                self.check_queue(),
                self.check_rate_limiter(),
            ]

            if detailed:
                components.append(self.check_templates())

            # Determine overall status
            statuses = [c.status for c in components]

            if HealthStatus.UNHEALTHY in statuses:
                overall_status = HealthStatus.UNHEALTHY
            elif HealthStatus.DEGRADED in statuses:
                overall_status = HealthStatus.DEGRADED
            elif all(s == HealthStatus.HEALTHY for s in statuses):
                overall_status = HealthStatus.HEALTHY
            else:
                overall_status = HealthStatus.UNKNOWN

            # Build report
            health = SystemHealth(
                status=overall_status,
                version=__version__,
                uptime_seconds=self.uptime,
                timestamp=utc_iso(),
                components=components,
                system=self.get_system_info() if detailed else {}
            )

            self._last_check = health

            # Check for alerts
            self._check_alerts(health)

            return health

    def quick_check(self) -> dict[str, str]:
        """
        Quick liveness check (for k8s probes)

        Returns:
            Simple status dict
        """
        return {
            "status": "ok",
            "timestamp": utc_iso()
        }

    def readiness_check(self) -> dict[str, Any]:
        """
        Readiness check (for k8s probes)

        Returns:
            Readiness status
        """
        health = self.check_health(detailed=False)

        return {
            "ready": health.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED],
            "status": health.status.value,
            "checks": {c.name: c.status.value for c in health.components}
        }

    # =========================================================================
    # Alerting
    # =========================================================================

    def _check_alerts(self, health: SystemHealth):
        """Check for conditions requiring alerts"""
        for component in health.components:
            if component.status == HealthStatus.UNHEALTHY:
                self._add_alert(
                    level="critical",
                    component=component.name,
                    message=component.message
                )
            elif component.status == HealthStatus.DEGRADED:
                self._add_alert(
                    level="warning",
                    component=component.name,
                    message=component.message
                )

    def _add_alert(self, level: str, component: str, message: str):
        """Add an alert"""
        alert = {
            "level": level,
            "component": component,
            "message": message,
            "timestamp": utc_iso()
        }

        self._alerts.append(alert)

        # Keep only last 100 alerts
        if len(self._alerts) > 100:
            self._alerts = self._alerts[-100:]

        logger.warning(f"Health alert [{level}] {component}: {message}")

    def get_alerts(self, limit: int = 20) -> list[dict[str, Any]]:
        """Get recent alerts"""
        return self._alerts[-limit:]

    def clear_alerts(self):
        """Clear all alerts"""
        self._alerts = []


# =============================================================================
# Metrics Collection
# =============================================================================

class MetricsCollector:
    """
    Prometheus-compatible metrics collector

    Collects and exposes metrics in Prometheus format
    """

    def __init__(self):
        self._counters: dict[str, int] = {}
        self._gauges: dict[str, float] = {}
        self._histograms: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def increment(self, name: str, value: int = 1, labels: dict = None):
        """Increment a counter"""
        key = self._make_key(name, labels)
        with self._lock:
            self._counters[key] = self._counters.get(key, 0) + value

    def gauge(self, name: str, value: float, labels: dict = None):
        """Set a gauge value"""
        key = self._make_key(name, labels)
        with self._lock:
            self._gauges[key] = value

    def observe(self, name: str, value: float, labels: dict = None):
        """Record a histogram observation"""
        key = self._make_key(name, labels)
        with self._lock:
            if key not in self._histograms:
                self._histograms[key] = []
            self._histograms[key].append(value)
            # Keep last 1000 observations
            if len(self._histograms[key]) > 1000:
                self._histograms[key] = self._histograms[key][-1000:]

    def _make_key(self, name: str, labels: dict = None) -> str:
        """Create metric key with labels"""
        if not re.fullmatch(r"[a-zA-Z_:][a-zA-Z0-9_:]*", name):
            raise ValueError(f"Invalid Prometheus metric name: {name!r}")
        if not labels:
            return name
        normalized = []
        for label_name, label_value in sorted(labels.items()):
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", label_name):
                raise ValueError(f"Invalid Prometheus label name: {label_name!r}")
            escaped = str(label_value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
            normalized.append(f'{label_name}="{escaped}"')
        label_str = ",".join(normalized)
        return f"{name}{{{label_str}}}"

    def export_prometheus(self) -> str:
        """Export metrics in Prometheus format"""
        lines = [
            "# BOB Mailer Metrics",
            f"# Generated at {utc_iso()}",
            ""
        ]

        with self._lock:
            # Counters
            for key, value in self._counters.items():
                lines.append(f"bob_mailer_{key} {value}")

            # Gauges
            for key, value in self._gauges.items():
                lines.append(f"bob_mailer_{key} {value}")

            # Histograms (place _count/_sum/_avg suffixes before {labels})
            for key, values in self._histograms.items():
                if values:
                    if "{" in key:
                        base_name, label_part = key.split("{", 1)
                        suffix_labels = "{" + label_part
                    else:
                        base_name, suffix_labels = key, ""
                    lines.append(f"bob_mailer_{base_name}_count{suffix_labels} {len(values)}")
                    lines.append(f"bob_mailer_{base_name}_sum{suffix_labels} {sum(values)}")
                    lines.append(
                        f"bob_mailer_{base_name}_avg{suffix_labels} {sum(values)/len(values):.4f}"
                    )

        return "\n".join(lines)

    def export_json(self) -> dict[str, Any]:
        """Export metrics as JSON"""
        with self._lock:
            return {
                "counters": dict(self._counters),
                "gauges": dict(self._gauges),
                "histograms": {
                    k: {
                        "count": len(v),
                        "sum": sum(v) if v else 0,
                        "avg": sum(v)/len(v) if v else 0,
                        "min": min(v) if v else 0,
                        "max": max(v) if v else 0
                    }
                    for k, v in self._histograms.items()
                },
                "timestamp": utc_iso()
            }


# =============================================================================
# Global Instances
# =============================================================================

_health_monitor: HealthMonitor | None = None
_metrics_collector: MetricsCollector | None = None


def get_health_monitor() -> HealthMonitor:
    """Get global health monitor instance"""
    global _health_monitor
    if _health_monitor is None:
        _health_monitor = HealthMonitor()
    return _health_monitor


def get_metrics() -> MetricsCollector:
    """Get global metrics collector instance"""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector
