"""Healthcare RAG safety, citation verification, and PII scrubbing."""

from __future__ import annotations

import re
from typing import Any

UNSAFE_MEDICAL_ADVICE_RE = re.compile(
    r"\b(?:take\s+\d+\s*mg|you\s+(?:definitely\s+)?have\s+[a-z]+|i\s+diagnose|prescribe\s+you|stop\s+taking\s+your\s+medicine)\b",
    re.IGNORECASE,
)

URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)


def sanitize_outbound_prompt(text: str) -> str:
    """Scrub potential Aadhaar, ABHA, phone, and email before any optional external LLM call."""
    out = re.sub(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)", "[REDACTED_ID]", text or "")
    out = re.sub(r"(?<!\d)\d{2}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)", "[REDACTED_ABHA]", out)
    out = re.sub(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)", "[REDACTED_PHONE]", out)
    out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[REDACTED_EMAIL]", out)
    return out


def verify_grounded_answer(
    answer_text: str,
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check answer does not fabricate URLs or make unauthorized clinical diagnoses/prescriptions."""
    warnings: list[str] = []
    allowed_urls = {str(c.get("source_url") or "").rstrip("/") for c in citations if c.get("source_url")}
    found_urls = {u.rstrip(".,;:)") for u in URL_IN_TEXT_RE.findall(answer_text or "")}
    unverified_urls = [u for u in found_urls if u.rstrip("/") not in allowed_urls]

    if unverified_urls:
        warnings.append("unverified_url_removed")
    if UNSAFE_MEDICAL_ADVICE_RE.search(answer_text or ""):
        warnings.append("unsafe_clinical_language_detected")

    clean_answer = answer_text or ""
    for u in unverified_urls:
        clean_answer = clean_answer.replace(u, "[unverified link omitted]")

    is_safe = "unsafe_clinical_language_detected" not in warnings
    return {
        "safe": is_safe,
        "answer": clean_answer,
        "warnings": warnings,
        "verified_citation_count": len(allowed_urls),
    }
