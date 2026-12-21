"""Configurable multi-factor document quality scorer (0–100)."""

from __future__ import annotations

import re
from typing import Any

HEALTHCARE_KEYWORDS = {
    "hospital", "patient", "treatment", "procedure", "surgery", "diagnostic", "laboratory",
    "test", "price", "tariff", "rate", "charge", "room", "ward", "icu", "opd", "ipd",
    "scheme", "ayushman", "pmjay", "pm-jay", "cghs", "mohfw", "nha", "nhm", "guideline",
    "clinical", "insurance", "policy", "health", "medical", "doctor", "specialist",
    "department", "radiology", "pathology", "mri", "cbc", "xray", "x-ray", "ultrasound",
    "bhopal", "indore", "madhya", "pradesh", "india", "स्वास्थ्य", "अस्पताल", "योजना", "जांच",
}


def compute_quality_score(
    *,
    text: str,
    page_count: int,
    readable_ratio: float,
    source_authority: float,
    metadata_completeness: float,
    ocr_required: bool = False,
    ocr_processed: bool = False,
    approve_threshold: float = 65.0,
    quarantine_threshold: float = 40.0,
) -> dict[str, Any]:
    total_chars = len(text or "")
    avg_chars_per_page = total_chars / max(1, page_count)

    # 1. Text extraction success (0..25)
    if total_chars == 0:
        extraction_pts = 0.0
    elif avg_chars_per_page >= 400:
        extraction_pts = 25.0
    elif avg_chars_per_page >= 150:
        extraction_pts = 18.0
    elif avg_chars_per_page >= 40:
        extraction_pts = 11.0
    else:
        extraction_pts = 4.0

    # 2. Readability (0..20)
    readability_pts = 20.0 * max(0.0, min(1.0, readable_ratio)) if total_chars > 0 else 0.0

    # 3. Healthcare domain relevance (0..20)
    tokens = set(re.findall(r"[\w\u0900-\u097f]+", (text or "").lower()))
    kw_hits = len(tokens & HEALTHCARE_KEYWORDS)
    relevance_pts = min(20.0, kw_hits * 2.5) if total_chars > 0 else 0.0

    # 4. Source reliability / authority (0..20)
    authority_pts = 20.0 * max(0.0, min(1.0, source_authority))

    # 5. Metadata completeness (0..15)
    meta_pts = 15.0 * max(0.0, min(1.0, metadata_completeness))

    # Note: OCR-pending PDFs without text cannot score as approved
    score = extraction_pts + readability_pts + relevance_pts + authority_pts + meta_pts
    if ocr_required and not ocr_processed and total_chars < 100:
        decision = "quarantine"
    elif score >= approve_threshold and total_chars >= 80:
        decision = "approved"
    elif score >= quarantine_threshold:
        decision = "quarantine"
    else:
        decision = "rejected"

    return {
        "score": round(score, 2),
        "decision": decision,
        "breakdown": {
            "extraction": round(extraction_pts, 2),
            "readability": round(readability_pts, 2),
            "relevance": round(relevance_pts, 2),
            "source_authority": round(authority_pts, 2),
            "metadata_completeness": round(meta_pts, 2),
        },
        "keyword_hits": kw_hits,
        "note": "Readability score does not prove clinical accuracy.",
    }
