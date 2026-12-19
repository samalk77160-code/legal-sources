"""Public fallback for the shared PDF extraction helpers.

The maintainers' full implementation lives in a private repository (it was
removed from the public tree in the "Sync from private repo" commit), which
left most scrapers failing with ModuleNotFoundError. This module provides the
same call signatures using pdfplumber with a pypdf fallback.

Differences from the private version:
- No database de-duplication: ``preload_existing_ids`` returns an empty set and
  ``extract_pdf_markdown`` always extracts, so ``force`` has no effect.
- OCR is used only when pytesseract and pdf2image are installed.
"""

from __future__ import annotations

import io
import logging
import time
from typing import Optional

logger = logging.getLogger("legal-data-hunter")

DEFAULT_MAX_PDF_BYTES = 100 * 1024 * 1024
DEFAULT_TIMEOUT = 120
_USER_AGENT = "LegalDataHunter/1.0 (+https://github.com/worldwidelaw/legal-sources)"


def read_capped(
    resp,
    max_size: int = DEFAULT_MAX_PDF_BYTES,
    wall_clock: Optional[float] = None,
    label: str = "",
) -> bytes:
    """Read a streamed ``requests`` response, enforcing size and time limits."""
    deadline = time.monotonic() + wall_clock if wall_clock else None
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_size:
            raise ValueError(f"Download exceeds {max_size} bytes: {label}")
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError(f"Download exceeded {wall_clock}s: {label}")
        chunks.append(chunk)
    return b"".join(chunks)


def _fetch_pdf_bytes(
    pdf_url: str,
    timeout: float = DEFAULT_TIMEOUT,
    max_size: int = DEFAULT_MAX_PDF_BYTES,
) -> Optional[bytes]:
    import requests

    try:
        with requests.get(
            pdf_url,
            timeout=timeout,
            stream=True,
            headers={"User-Agent": _USER_AGENT},
        ) as resp:
            resp.raise_for_status()
            return read_capped(resp, max_size=max_size, wall_clock=timeout * 2, label=pdf_url)
    except Exception as e:  # noqa: BLE001 - callers treat None as "no document"
        logger.warning(f"PDF download failed for {pdf_url}: {e}")
        return None


def _extract_page_columnwise(page) -> str:
    """Extract a pdfplumber page, reading a two-column layout left then right."""
    try:
        width = page.width
        words = page.extract_words() or []
        midpoint = width / 2
        straddling = [w for w in words if w["x0"] < midpoint < w["x1"]]
        if words and len(straddling) <= max(2, len(words) // 50):
            left = page.crop((0, 0, midpoint, page.height)).extract_text() or ""
            right = page.crop((midpoint, 0, width, page.height)).extract_text() or ""
            return "\n".join(t for t in (left.strip(), right.strip()) if t)
        return page.extract_text() or ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"Column-wise extraction failed: {e}")
        return ""


def _ocr_available() -> bool:
    try:
        import pdf2image  # noqa: F401
        import pytesseract

        pytesseract.get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001
        return False


def _ocr(pdf_bytes: bytes) -> str:
    try:
        import pytesseract
        from pdf2image import convert_from_bytes

        images = convert_from_bytes(pdf_bytes)
        return "\n\n".join(pytesseract.image_to_string(img) for img in images).strip()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"OCR failed: {e}")
        return ""


def _extract(pdf_bytes: bytes, *_args, **_kwargs) -> str:
    """Return plain text from PDF bytes, or an empty string."""
    if not pdf_bytes:
        return ""
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            text = "\n\n".join(p.extract_text() or "" for p in pdf.pages).strip()
        if text:
            return text
    except Exception as e:  # noqa: BLE001
        logger.debug(f"pdfplumber failed: {e}, trying pypdf")
    try:
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        text = "\n\n".join(p.extract_text() or "" for p in reader.pages).strip()
        if text:
            return text
    except Exception as e:  # noqa: BLE001
        logger.debug(f"pypdf failed: {e}")
    if _ocr_available():
        return _ocr(pdf_bytes)
    return ""


def extract_pdf_markdown(
    source: Optional[str] = None,
    source_id: Optional[str] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_url: Optional[str] = None,
    table: Optional[str] = None,
    force: bool = False,
    **_kwargs,
) -> Optional[str]:
    """Extract text from a PDF given as bytes or a URL. Returns None on failure."""
    if pdf_bytes is None and pdf_url:
        pdf_bytes = _fetch_pdf_bytes(pdf_url)
    if not pdf_bytes:
        return None
    text = _extract(pdf_bytes)
    if not text:
        logger.warning(f"No text extracted from PDF ({source}/{source_id})")
        return None
    return text


def preload_existing_ids(source: Optional[str] = None, table: Optional[str] = None, **_kwargs) -> set:
    """Return IDs already stored for a source. Always empty without the private DB layer."""
    return set()
