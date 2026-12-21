"""Deterministic offline fallbacks when OpenRouter is unavailable or unconfigured."""

from __future__ import annotations

from typing import Any


def local_choice(options: list[str]) -> tuple[str, str]:
    return options[0], "deterministic_demo"


def build_grounded_fallback_answer(
    query: str,
    citations: list[dict[str, Any]],
    *,
    locale: str = "en",
    structured_text: str = "",
) -> str:
    """Synthesize a safe, source-grounded answer strictly from retrieved snippets without inventing facts."""
    hi = locale == "hi"
    parts: list[str] = []
    if structured_text:
        parts.append(structured_text.strip())

    if citations:
        header = "सत्यापित स्रोतों से संबंधित जानकारी:" if hi else "Relevant verified source excerpts:"
        lines = [header]
        for idx, c in enumerate(citations[:3], start=1):
            title = c.get("title") or "Verified source"
            page = c.get("page_number")
            snippet = (c.get("snippet") or "").strip()
            ref = f" (p.{page})" if page else ""
            lines.append(f"[{idx}] {title}{ref}: {snippet[:220]}")
        parts.append("\n".join(lines))

    if not parts:
        return (
            "इस प्रश्न के लिए अभी सत्यापित दस्तावेज़ उपलब्ध नहीं हैं। कृपया प्रश्न स्पष्ट करें या जिला/सेवा का नाम लिखें।"
            if hi
            else "No verified documents matched this query yet. Please clarify the hospital, district, or service name."
        )

    disclaimer = (
        "नोट: यह जानकारी केवल सूचनात्मक मार्गदर्शन के लिए है, निदान नहीं। वर्तमान शुल्क और पात्रता की सीधे पुष्टि करें।"
        if hi
        else "Note: Informational guidance only — not a diagnosis or binding quote. Confirm current fees and eligibility directly."
    )
    parts.append(disclaimer)
    return "\n\n".join(parts)
