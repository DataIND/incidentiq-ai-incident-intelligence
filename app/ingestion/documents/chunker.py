"""Splits documents into overlapping chunks that respect headings and paragraphs."""

import re
from dataclasses import dataclass

from app.core.tokens import estimate_tokens

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    heading: str  # path such as "Runbook > Rollback"
    content: str

    @property
    def embedding_text(self) -> str:
        return f"{self.heading}\n{self.content}" if self.heading else self.content


def _sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []
    in_code = False

    def close() -> None:
        body = "\n".join(lines).strip()
        if body:
            sections.append((" > ".join(title for _, title in path)[:300], body))
        lines.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = None if in_code else _HEADING.match(line)
        if match:
            close()
            level = len(match[1])
            path = [item for item in path if item[0] < level]
            path.append((level, match[2]))
        else:
            lines.append(line)
    close()
    return sections


def _pieces(text: str, limit: int) -> list[str]:
    """Split into paragraphs, then sentences, then fixed widths, only as needed."""
    if estimate_tokens(text) <= limit:
        return [text]
    for splitter in (
        lambda t: re.split(r"\n\s*\n", t),
        lambda t: t.splitlines(),
        lambda t: _SENTENCE.split(t),
    ):
        parts = [part for part in splitter(text) if part.strip()]
        if len(parts) > 1:
            return [piece for part in parts for piece in _pieces(part, limit)]
    width = limit * 3
    return [text[i : i + width] for i in range(0, len(text), width)]


def chunk_text(text: str, *, max_tokens: int, overlap_tokens: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, body in _sections(text):
        current: list[str] = []
        fresh = False  # whether ``current`` holds more than repeated overlap
        for piece in _pieces(body, max_tokens):
            if fresh and estimate_tokens("\n\n".join([*current, piece])) > max_tokens:
                chunks.append(Chunk(heading, "\n\n".join(current)))
                tail = current[-1]
                current = [tail] if estimate_tokens(tail) <= overlap_tokens else []
            current.append(piece)
            fresh = True
        if fresh:
            chunks.append(Chunk(heading, "\n\n".join(current)))
    return chunks
