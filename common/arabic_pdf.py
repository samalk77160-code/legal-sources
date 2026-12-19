"""Public fallback for right-to-left (Arabic/Hebrew/Persian) PDF helpers."""

from __future__ import annotations

import re

from common.pdf_extract import _extract

_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_RTL = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_LETTER = re.compile(r"[^\W\d_]")


def _ratio(pattern: re.Pattern, text: str) -> float:
    letters = len(_LETTER.findall(text or ""))
    return len(pattern.findall(text or "")) / letters if letters else 0.0


def looks_arabic(text: str, threshold: float = 0.3) -> bool:
    return _ratio(_ARABIC, text) >= threshold


def looks_rtl(text: str, threshold: float = 0.3) -> bool:
    return _ratio(_RTL, text) >= threshold


def extract_rtl_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text, reversing lines that come out in visual (reversed) order."""
    text = _extract(pdf_bytes)
    if not text:
        return ""
    lines = []
    for line in text.splitlines():
        reversed_line = line[::-1]
        lines.append(reversed_line if _looks_visually_reversed(line) else line)
    return "\n".join(lines)


def _looks_visually_reversed(line: str) -> bool:
    # Arabic definite article "ال" is extremely common; in visual order it reads "لا" + word-start.
    forward = line.count(" ال")
    backward = line.count("لا ")
    return backward > forward and backward >= 2


def extract_arabic_pdf_text(pdf_bytes: bytes) -> str:
    return extract_rtl_pdf_text(pdf_bytes)
