"""Model selection & capability-aware fallback routing for OpenRouter."""

from __future__ import annotations

from typing import Any

from .model_config import get_fallback_model, get_primary_model


def candidates(
    rows: list[dict[str, Any]],
    *,
    require_tools: bool = False,
    limit: int = 3,
) -> list[str]:
    """Select ordered text-capable models: configured primary -> fallback -> discovered free models."""
    primary = get_primary_model()
    fallback = get_fallback_model()

    available: dict[str, dict[str, Any]] = {}
    for row in rows:
        mid = row.get("id")
        if not mid:
            continue
        arch = row.get("architecture") or {}
        in_mod = arch.get("input_modalities") or ["text"]
        out_mod = arch.get("output_modalities") or ["text"]
        if "text" not in in_mod or "text" not in out_mod:
            continue
        if require_tools:
            sup = row.get("supported_parameters") or []
            if "tools" not in sup:
                continue
        available[str(mid)] = row

    free: list[str] = []
    for key, row in available.items():
        pricing = row.get("pricing") or {}
        try:
            if float(pricing.get("prompt", 1)) == 0.0 and float(pricing.get("completion", 1)) == 0.0:
                free.append(key)
        except (ValueError, TypeError):
            continue

    ordered: list[str] = []
    for m in (primary, fallback, *free):
        if m and m in available and m not in ordered:
            ordered.append(m)
    return ordered[:limit]
