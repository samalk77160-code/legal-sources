"""Public fallback for Word (.doc/.docx) text extraction."""

from __future__ import annotations

import io
import re
import zipfile
from html import unescape

_TEXT_RUN = re.compile(rb"[\x20-\x7E\x80-\xFF\r\n\t]{4,}")


def _docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    return unescape(re.sub(r"<[^>]+>", "", xml)).strip()


def extract_doc_text(data: bytes, encoding: str = "cp1252") -> str:
    """Best-effort text from a legacy binary .doc file."""
    if not data:
        return ""
    if data[:2] == b"PK":
        return _docx_text(data)
    try:
        import olefile

        ole = olefile.OleFileIO(io.BytesIO(data))
        stream = ole.openstream("WordDocument").read()
    except Exception:  # noqa: BLE001 - fall back to scanning raw bytes
        stream = data
    utf16 = stream.decode("utf-16-le", errors="ignore")
    utf16_text = "".join(ch for ch in utf16 if ch.isprintable() or ch in "\r\n\t")
    if sum(ch.isalpha() for ch in utf16_text) > len(utf16_text) * 0.5:
        return re.sub(r"\r", "\n", utf16_text).strip()
    runs = _TEXT_RUN.findall(stream)
    return "\n".join(r.decode(encoding, errors="replace") for r in runs).strip()


def extract_word_text(data: bytes) -> str:
    if data[:2] == b"PK":
        return _docx_text(data)
    return extract_doc_text(data)
