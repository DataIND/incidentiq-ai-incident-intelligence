"""Text extraction from uploaded documents."""

import io
import re
import unicodedata
import zipfile
from pathlib import PurePath

from app.core.exceptions import ValidationFailedError

MAX_TEXT_CHARS = 5_000_000
_MAX_DOCX_UNPACKED = 200 * 1024 * 1024
CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


def detect_extension(filename: str, data: bytes) -> str:
    """Check the extension against the actual content; the client's type is not trusted."""
    extension = PurePath(filename).suffix.lower()
    if extension not in CONTENT_TYPES:
        raise ValidationFailedError(f"Supported file types: {', '.join(CONTENT_TYPES)}")
    valid = {
        ".pdf": data[:1024].lstrip().startswith(b"%PDF-"),
        ".docx": data.startswith(b"PK\x03\x04"),
    }.get(extension, b"\x00" not in data[:8192])
    if not valid:
        raise ValidationFailedError(f"The file content is not valid {extension[1:].upper()}")
    return extension


def extract_text(filename: str, data: bytes) -> str:
    """Return cleaned text. Word headings become Markdown so chunking can use them."""
    extension = detect_extension(filename, data)
    try:
        if extension == ".pdf":
            text = _pdf(data)
        elif extension == ".docx":
            text = _docx(data)
        else:
            text = data.decode("utf-8-sig", errors="replace")
    except ValidationFailedError:
        raise
    except Exception as exc:  # parser libraries raise many types on damaged files
        raise ValidationFailedError(f"The file could not be read: {type(exc).__name__}") from exc
    text = _clean(text)
    if not text:
        raise ValidationFailedError("No text found; scanned documents need OCR first")
    if len(text) > MAX_TEXT_CHARS:
        raise ValidationFailedError("The document contains too much text")
    return text


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValidationFailedError("The PDF is password protected")
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _docx(data: bytes) -> str:
    from docx import Document
    from docx.table import Table

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(info.file_size for info in archive.infolist()) > _MAX_DOCX_UNPACKED:
            raise ValidationFailedError("The document is too large when unpacked")
    lines = []
    for block in Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            lines += [" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows]
            continue
        style = (block.style.name or "") if block.style else ""
        level = re.match(r"Heading (\d)", style)
        lines.append(f"{'#' * int(level[1])} {block.text}" if level else block.text)
    return "\n\n".join(lines)


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\x00", "").replace("\r\n", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
