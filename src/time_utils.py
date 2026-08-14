"""UTC time helpers used by the v3.0 runtime.

The old code used naive ``datetime.utcnow()`` values throughout the system.
Those values are easy to compare incorrectly when a deployment is not running
in UTC.  These helpers keep persisted timestamps explicitly UTC-aware while
accepting legacy naive values during migration.
"""

from __future__ import annotations

from datetime import datetime, UTC


UTC = UTC
DateTimeLike = datetime | str


def utc_now() -> datetime:
    """Return the current time as an aware UTC datetime."""

    return datetime.now(UTC)


def utc_iso(value: datetime | None = None) -> str:
    """Serialize a datetime as an ISO-8601 UTC timestamp."""

    current = value or utc_now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current.astimezone(UTC).isoformat()


def parse_datetime(value: DateTimeLike | None) -> datetime | None:
    """Parse an ISO timestamp and normalize it to aware UTC.

    Legacy database rows may contain naive timestamps.  They were written as
    UTC by the previous implementation, so they are interpreted as UTC here.
    """

    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def is_due(value: DateTimeLike | None, now: datetime | None = None) -> bool:
    """Return whether an optional scheduled timestamp is due."""

    if value is None:
        return True
    scheduled = parse_datetime(value)
    return scheduled <= (now or utc_now())
