"""Checks applied to every log entry before it is stored."""

from datetime import UTC, datetime, timedelta

MAX_MESSAGE_CHARS = 8_000
MAX_ATTRIBUTES = 50
_MAX_FUTURE = timedelta(minutes=10)


def rejection_reason(
    timestamp: datetime, message: str, attributes: dict[str, object], *, retention_days: int
) -> str | None:
    """Why an entry cannot be accepted, or None if it can."""
    now = datetime.now(UTC)
    if not message.strip():
        return "message is empty"
    if timestamp > now + _MAX_FUTURE:
        return "timestamp is in the future"
    if timestamp < now - timedelta(days=retention_days):
        return "timestamp is older than the retention period"
    if len(attributes) > MAX_ATTRIBUTES:
        return f"more than {MAX_ATTRIBUTES} attributes"
    return None
