"""Canonical levels, message templates and deduplication keys."""

import hashlib
import re
import uuid
from datetime import datetime

from app.core.constants import LogLevel

_LEVELS = {
    "trace": LogLevel.DEBUG,
    "debug": LogLevel.DEBUG,
    "info": LogLevel.INFO,
    "notice": LogLevel.INFO,
    "warn": LogLevel.WARNING,
    "warning": LogLevel.WARNING,
    "err": LogLevel.ERROR,
    "error": LogLevel.ERROR,
    "critical": LogLevel.CRITICAL,
    "crit": LogLevel.CRITICAL,
    "fatal": LogLevel.CRITICAL,
    "panic": LogLevel.CRITICAL,
}
_MASKS = (
    (re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{12,}\b", re.I), "<hex>"),
    (re.compile(r"\d+(?:\.\d+)?"), "<n>"),
)


def normalise_level(level: str) -> LogLevel:
    return _LEVELS.get(level.strip().lower(), LogLevel.INFO)


def message_template(message: str) -> str:
    """Mask the variable parts of a message so that repeats group together."""
    template = message.splitlines()[0][:500] if message else ""
    for pattern, replacement in _MASKS:
        template = pattern.sub(replacement, template)
    return template


def dedupe_key(
    *,
    service_id: uuid.UUID,
    environment_id: uuid.UUID | None,
    event_id: str | None,
    timestamp: datetime,
    level: LogLevel,
    message: str,
    trace_id: str | None,
) -> str:
    """Identify a log entry, so that a retried batch is stored once.

    Senders that emit identical lines within one timestamp should set ``event_id``.
    """
    identity = (
        [event_id] if event_id else [timestamp.isoformat(), level.value, message, trace_id or ""]
    )
    raw = "\x1f".join([str(service_id), str(environment_id), *identity])
    return hashlib.sha256(raw.encode()).hexdigest()
