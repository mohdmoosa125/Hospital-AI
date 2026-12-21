"""Text cleaning preserving original provenance and never altering clinical numbers."""

from __future__ import annotations

import re
import unicodedata

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MULTI_SPACE_RE = re.compile(r"[ \t\u00a0]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
PAGE_MARKER_ONLY_RE = re.compile(r"^\s*(?:page\s*\d+(?:\s*of\s*\d+)?|\d+\s*/\s*\d+)\s*$", re.IGNORECASE)


def clean_text(raw: str, *, preserve_case: bool = True, drop_page_markers: bool = False) -> str:
    """Normalize Unicode NFC, strip control chars, repair hyphenated wraps, keep clinical values intact."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFC", raw)
    text = CONTROL_CHARS_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Rejoin simple line-break hyphenated words (letters only so ranges like "500-\n1000" stay intact)
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)
    # Collapse horizontal whitespace per line while preserving paragraph breaks
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        line = MULTI_SPACE_RE.sub(" ", line).strip()
        if drop_page_markers and PAGE_MARKER_ONLY_RE.match(line):
            continue
        cleaned_lines.append(line)
    out = "\n".join(cleaned_lines)
    out = MULTI_NEWLINE_RE.sub("\n\n", out).strip()
    return out if preserve_case else out.lower()


def readable_char_ratio(text: str) -> float:
    if not text:
        return 0.0
    valid = 0
    total = 0
    for ch in text:
        if ch.isspace():
            continue
        total += 1
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N", "P", "S") or "\u0900" <= ch <= "\u097f":
            valid += 1
    return (valid / total) if total else 0.0


def detect_script_language(text: str) -> str:
    """Lightweight offline language detection (en / hi / hinglish / mixed)."""
    if not text:
        return "en"
    dev = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    latin = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    total = dev + latin
    if total == 0:
        return "en"
    if dev / total > 0.35:
        return "hi" if latin / total < 0.25 else "mixed"
    hinglish_markers = {"kya", "hai", "hain", "ka", "ki", "ke", "mein", "me", "kitna", "kharcha", "kharch", "kaunsa", "batao", "sasta", "yojana", "aspatal", "ilaj", "jaanch"}
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if len(tokens & hinglish_markers) >= 2:
        return "hinglish"
    return "en"
