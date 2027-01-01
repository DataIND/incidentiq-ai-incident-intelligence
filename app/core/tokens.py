"""Token estimates that need no tokenizer.

Providers use different tokenizers, and budgets only need a safe upper bound:
3.5 characters per token slightly overestimates for English prose and logs.
"""

import math

_CHARS_PER_TOKEN = 3.5


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / _CHARS_PER_TOKEN)


def truncate_to_tokens(text: str, tokens: int) -> str:
    limit = int(tokens * _CHARS_PER_TOKEN)
    return text if len(text) <= limit else text[: max(limit - 1, 0)].rstrip() + "…"
