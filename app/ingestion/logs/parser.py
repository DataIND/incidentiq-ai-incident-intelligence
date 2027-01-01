"""Parses raw log files: JSON lines or timestamped text."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

_TEXT_LINE = re.compile(
    r"^\[?(?P<ts>\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s+"
    r"(?:\[?(?P<level>TRACE|DEBUG|INFO|NOTICE|WARN(?:ING)?|ERROR|ERR|CRITICAL|FATAL)\]?[\s:-]+)?"
    r"(?P<message>.*)$",
    re.I,
)
_KEYS = {
    "timestamp": ("timestamp", "ts", "time", "@timestamp"),
    "level": ("level", "severity", "lvl", "levelname"),
    "message": ("message", "msg", "event"),
    "trace_id": ("trace_id", "traceId", "traceid"),
}


@dataclass
class ParsedLog:
    timestamp: datetime
    level: str
    message: str
    trace_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


def parse_timestamp(value: object) -> datetime | None:
    """Accept ISO 8601 and Unix seconds or milliseconds; assume UTC without an offset."""
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, UTC)
        parsed = datetime.fromisoformat(str(value).replace(",", "."))
    except (ValueError, OverflowError, OSError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _parse_json(line: str) -> ParsedLog | None:
    try:
        data = json.loads(line)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    found: dict[str, Any] = {}
    for name, aliases in _KEYS.items():
        key = next((alias for alias in aliases if alias in data), None)
        found[name] = data.pop(key) if key else None
    timestamp = parse_timestamp(found["timestamp"])
    if timestamp is None or not found["message"]:
        return None
    return ParsedLog(
        timestamp=timestamp,
        level=str(found["level"] or "info"),
        message=str(found["message"]),
        trace_id=str(found["trace_id"]) if found["trace_id"] else None,
        attributes=data,
    )


def parse_log_text(text: str) -> Iterator[ParsedLog | None]:
    """Yield one entry per record, or None for a line that belongs to nothing.

    A line without a timestamp continues the previous record, which keeps stack
    traces together with the error that produced them.
    """
    current: ParsedLog | None = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith("{") and (parsed := _parse_json(line)):
            if current:
                yield current
            current = parsed
            continue
        match = _TEXT_LINE.match(line)
        timestamp = parse_timestamp(match["ts"]) if match else None
        if match and timestamp:
            if current:
                yield current
            current = ParsedLog(timestamp, match["level"] or "info", match["message"])
        elif current:
            current.message += "\n" + line
        else:
            yield None
    if current:
        yield current
