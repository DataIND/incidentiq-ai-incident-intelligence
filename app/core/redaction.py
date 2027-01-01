"""Removal of credentials and personal data from untrusted text.

Applied when logs are ingested, before any text reaches an LLM, and to our own logs.
"""

import re
from typing import Any

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"), "[REDACTED_JWT]"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED]"),
    # user:password@host inside connection strings
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*:)[^\s@/]+@", re.I), r"\1[REDACTED]@"),
    (
        re.compile(
            r"(?i)([\"']?\b[\w-]*(?:password|passwd|pwd|secret|token|api[_-]?key)\b[\"']?"
            r"\s*[=:]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;&}\"']+)"
        ),
        r"\1[REDACTED]",
    ),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]*\w\b"), "[REDACTED_EMAIL]"),
)
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _mask_card(match: re.Match[str]) -> str:
    """Mask only numbers that pass the Luhn check, so ids and timestamps survive."""
    digits = [int(c) for c in match.group() if c.isdigit()]
    total = sum(
        d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(reversed(digits))
    )
    return "[REDACTED_CARD]" if total % 10 == 0 else match.group()


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return _CARD.sub(_mask_card, text)


def redact_value(value: Any) -> Any:
    """Redact strings anywhere inside a JSON-like structure."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {
            str(k): "[REDACTED]" if _is_secret_key(str(k)) else redact_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact_value(item) for item in value]
    return value


def _is_secret_key(key: str) -> bool:
    return bool(re.search(r"(?i)(password|passwd|secret|token|api[_-]?key|authorization)$", key))
