"""Builds queries for PostgreSQL full-text search."""

import re

_WORD = re.compile(r"[A-Za-z0-9_]{2,}")
_MAX_TERMS = 32
# The "simple" search configuration used for logs has no stop words of its own.
_STOP_WORDS = {
    "a",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "last",
    "not",
    "of",
    "on",
    "or",
    "than",
    "that",
    "the",
    "this",
    "to",
    "was",
    "were",
    "when",
    "which",
    "why",
    "with",
}


def or_query(text: str) -> str:
    """Match any term: questions rarely share every word with the answer.

    Ranking rewards results that match more terms. Only word characters are kept, so
    the result is always valid ``to_tsquery`` syntax.
    """
    terms = dict.fromkeys(word.lower() for word in _WORD.findall(text))
    return " | ".join([term for term in terms if term not in _STOP_WORDS][:_MAX_TERMS])
