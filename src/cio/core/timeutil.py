"""Time helpers. The whole project uses timezone-aware UTC times."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    """The current time in UTC."""
    return datetime.now(timezone.utc)


def to_iso(moment: datetime) -> str:
    """UTC text such as ``2026-10-31T10:15:01.123Z``. Naive datetimes are refused."""
    if moment.tzinfo is None:
        raise ValueError("naive datetime: attach a time zone first")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_iso(text: object) -> datetime | None:
    """Read an ISO 8601 time with a time zone. Returns None if it cannot be read.

    Times without a time zone are refused on purpose: guessing the zone would
    be a silent assumption.
    """
    if not isinstance(text, str):
        return None
    value = text.strip()
    if value[-1:] in ("Z", "z"):
        value = value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)
