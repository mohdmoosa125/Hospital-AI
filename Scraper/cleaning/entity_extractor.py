"""Context-aware healthcare entity extractor built on reusable regex patterns."""

from __future__ import annotations

from typing import Any

from .normalization import normalize_date_iso, normalize_entity_list, normalize_inr, normalize_phone, normalize_price_range
from . import regex_patterns as rx


def extract_entities(text: str) -> dict[str, Any]:
    """Extract structured entities while preserving raw source text unchanged."""
    if not text:
        return {}

    headings = [
        ln.strip()
        for ln in text.splitlines()
        if 4 <= len(ln.strip()) <= 95 and rx.HEADING_RE.match(ln.strip())
    ]

    price_ranges: list[dict[str, Any]] = []
    for m in rx.PRICE_RANGE_RE.finditer(text):
        norm = normalize_price_range(m.group(1), m.group(2))
        if norm:
            price_ranges.append(norm)

    amounts: list[float] = []
    for m in rx.CURRENCY_INR_RE.finditer(text):
        val = normalize_inr(m.group(1))
        if val is not None:
            amounts.append(val)

    return {
        "hospital_names": normalize_entity_list([m.group(1) for m in rx.HOSPITAL_NAME_RE.finditer(text)])[:25],
        "specialties": normalize_entity_list([m.group(1) for m in rx.SPECIALTY_RE.finditer(text)])[:30],
        "departments": normalize_entity_list([m.group(1) for m in rx.DEPARTMENT_RE.finditer(text)])[:25],
        "phones": normalize_entity_list([normalize_phone(m.group(0)) for m in rx.PHONE_RE.finditer(text)])[:20],
        "emails": normalize_entity_list([m.group(0) for m in rx.EMAIL_RE.finditer(text)])[:20],
        "urls": normalize_entity_list([m.group(0) for m in rx.URL_RE.finditer(text)])[:30],
        "pin_codes": normalize_entity_list([m.group(0) for m in rx.PIN_CODE_RE.finditer(text)])[:20],
        "currency_inr_values": sorted(set(amounts))[:40],
        "price_ranges": price_ranges[:30],
        "dates": normalize_entity_list([normalize_date_iso(m.group(0)) for m in rx.DATE_RE.finditer(text)])[:30],
        "diagnostic_tests": normalize_entity_list([m.group(1) for m in rx.DIAGNOSTIC_TEST_RE.finditer(text)])[:30],
        "procedures": normalize_entity_list([m.group(1) for m in rx.PROCEDURE_RE.finditer(text)])[:30],
        "room_categories": normalize_entity_list([m.group(1) for m in rx.ROOM_CATEGORY_RE.finditer(text)])[:20],
        "document_ids": normalize_entity_list([m.group(0) for m in rx.DOC_ID_RE.finditer(text)])[:20],
        "headings": normalize_entity_list(headings)[:40],
    }
