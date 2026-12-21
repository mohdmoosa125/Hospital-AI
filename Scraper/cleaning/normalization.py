"""Normalization helpers for currency, dates, phones, PIN codes, and clinical labels."""

from __future__ import annotations

import re
from typing import Any


def normalize_inr(raw_value: str) -> float | None:
    cleaned = re.sub(r"[^\d.]", "", str(raw_value or ""))
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        return val if val >= 0 else None
    except ValueError:
        return None


def normalize_phone(raw_phone: str) -> str:
    digits = re.sub(r"\D", "", str(raw_phone or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    return digits


def normalize_date_iso(raw_date: str) -> str:
    """Convert common Indian DD/MM/YYYY or DD-MM-YYYY strings to YYYY-MM-DD when unambiguous."""
    s = str(raw_date or "").strip()
    m_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        return s
    m_dmy = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m_dmy:
        d, m, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if 1 <= d <= 31 and 1 <= m <= 12:
            return f"{y:04d}-{m:02d}-{d:02d}"
    return s


def normalize_entity_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        clean = re.sub(r"\s+", " ", str(v or "")).strip(" ,;:-")
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def normalize_price_range(lo_raw: str, hi_raw: str) -> dict[str, Any] | None:
    lo = normalize_inr(lo_raw)
    hi = normalize_inr(hi_raw)
    if lo is None or hi is None:
        return None
    if lo > hi:
        lo, hi = hi, lo
    return {"min": lo, "max": hi, "currency": "INR"}
