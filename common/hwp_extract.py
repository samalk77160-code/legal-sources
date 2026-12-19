"""Public fallback for Korean HWP/HWPX text extraction."""

from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from html import unescape
from typing import Optional

_HWPTAG_PARA_TEXT = 67


def _hwpx_text(data: bytes) -> str:
    parts = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for name in sorted(n for n in zf.namelist() if re.match(r"Contents/section\d+\.xml", n)):
            xml = zf.read(name).decode("utf-8", errors="replace")
            xml = re.sub(r"</hp:p>", "\n", xml)
            parts.append(unescape(re.sub(r"<[^>]+>", "", xml)))
    return "\n".join(parts).strip()


def _hwp5_text(data: bytes) -> str:
    import olefile

    ole = olefile.OleFileIO(io.BytesIO(data))
    compressed = bool(ole.openstream("FileHeader").read()[36] & 1)
    sections = sorted(
        (e for e in ole.listdir() if e[0] == "BodyText"),
        key=lambda e: int(e[1].replace("Section", "") or 0),
    )
    out = []
    for entry in sections:
        raw = ole.openstream(entry).read()
        if compressed:
            raw = zlib.decompress(raw, -15)
        pos = 0
        while pos + 4 <= len(raw):
            header = struct.unpack_from("<I", raw, pos)[0]
            tag, size = header & 0x3FF, (header >> 20) & 0xFFF
            pos += 4
            if size == 0xFFF:
                size = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
            if tag == _HWPTAG_PARA_TEXT:
                text = raw[pos : pos + size].decode("utf-16-le", errors="ignore")
                out.append("".join(ch for ch in text if ch.isprintable() or ch == "\t"))
            pos += size
    return "\n".join(out).strip()


def extract_hwp_any(data: bytes, name: str = "") -> Optional[str]:
    """Extract text from HWPX (zip), HWP 5 (OLE), or PDF content. Returns None on failure."""
    if not data:
        return None
    try:
        if data[:2] == b"PK":
            return _hwpx_text(data) or None
        if data[:4] == b"%PDF":
            from common.pdf_extract import _extract

            return _extract(data) or None
        return _hwp5_text(data) or None
    except Exception:  # noqa: BLE001 - callers treat None as unsupported
        return None
