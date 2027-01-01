"""Timestamps are stored as fixed-width UTC strings, so they sort and compare as text."""

from datetime import UTC, datetime

_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def to_timestamp(moment: datetime) -> str:
    """Format an aware datetime as `YYYY-MM-DDTHH:MM:SSZ`, dropping fractions of a second."""
    return moment.astimezone(UTC).strftime(_FORMAT)


def from_timestamp(text: str) -> datetime:
    return datetime.strptime(text, _FORMAT).replace(tzinfo=UTC)


def utc_now() -> str:
    return to_timestamp(datetime.now(UTC))
