import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.constants import LogLevel
from app.ingestion.logs.normalizer import dedupe_key, message_template, normalise_level
from app.ingestion.logs.parser import parse_log_text, parse_timestamp
from app.ingestion.logs.validators import rejection_reason


def test_stack_trace_stays_with_its_error() -> None:
    text = (
        "2026-01-05 10:00:00,123 ERROR Could not charge card\n"
        "Traceback (most recent call last):\n"
        "  TimeoutError\n"
        "2026-01-05T10:00:01Z INFO next request\n"
    )
    first, second = list(parse_log_text(text))
    assert first and second
    assert first.level == "ERROR"
    assert first.message.endswith("TimeoutError")
    assert first.timestamp == datetime(2026, 1, 5, 10, 0, 0, 123000, UTC)
    assert second.message == "next request"


def test_json_lines_with_aliases() -> None:
    line = '{"ts": 1767607200000, "msg": "slow query", "severity": "warn", "traceId": "t", "ms": 9}'
    [entry] = list(parse_log_text(line))
    assert entry
    assert (entry.message, entry.level, entry.trace_id) == ("slow query", "warn", "t")
    assert entry.attributes == {"ms": 9}
    assert entry.timestamp.year == 2026


def test_line_without_any_record_is_reported() -> None:
    assert list(parse_log_text("garbage")) == [None]


@pytest.mark.parametrize("value", ["not a date", None, float("inf")])
def test_invalid_timestamps(value: object) -> None:
    assert parse_timestamp(value) is None


def test_repeats_share_a_template() -> None:
    first = message_template("Timeout after 5003ms from 10.0.0.1:5432 id=7f9c24e8b1aa42d1")
    second = message_template("Timeout after 12ms from 10.0.0.9:5432 id=aa9c24e8b1aa42d9")
    assert first == second == "Timeout after <n>ms from <ip> id=<hex>"


def test_levels() -> None:
    assert normalise_level(" FATAL ") is LogLevel.CRITICAL
    assert normalise_level("unheard-of") is LogLevel.INFO


def test_event_id_identifies_an_entry() -> None:
    def key(event_id: str | None, message: str) -> str:
        return dedupe_key(
            service_id=uuid.UUID(int=1),
            environment_id=None,
            event_id=event_id,
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            level=LogLevel.INFO,
            message=message,
            trace_id=None,
        )

    assert key("a", "x") == key("a", "y")
    assert key("a", "x") != key("b", "x")
    assert key(None, "x") != key(None, "y")


def test_rejection_reasons() -> None:
    now = datetime.now(UTC)
    assert rejection_reason(now, "ok", {}, retention_days=30) is None
    assert "future" in str(rejection_reason(now + timedelta(hours=1), "m", {}, retention_days=30))
    assert "older" in str(rejection_reason(now - timedelta(days=31), "m", {}, retention_days=30))
    assert "empty" in str(rejection_reason(now, "  ", {}, retention_days=30))
