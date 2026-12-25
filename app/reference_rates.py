"""Government reference rates (CGHS 2025, AIIMS Bhopal) — lookup only, rule-based.

These are reimbursement ceilings / public-institution charges, NOT quotes for any
private hospital and NOT a price prediction. Data is produced by
``python -m Scraper.ingest_user_pdfs`` into ``data/reference/``.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

REF_DIR = Path(__file__).resolve().parents[1] / "data" / "reference"

# CGHS city classification for Madhya Pradesh (circular annexure): Y = Tier II, else Z.
_MP_TIER_Y = {"bhopal", "indore", "jabalpur", "gwalior", "ujjain"}

_STOP = {"and", "or", "of", "the", "with", "for", "per", "in", "to", "a", "an", "test", "charges", "charge"}


def city_tier(district: str | None) -> str:
    return "Y" if (district or "").strip().lower() in _MP_TIER_Y else "Z"


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in _STOP and len(t) > 1}


@lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    def read(name: str) -> dict[str, Any]:
        p = REF_DIR / name
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}

    cghs, aiims, bhopal = read("cghs_rates.json"), read("aiims_bhopal_rates.json"), read("bhopal_user_supplied.json")
    for it in cghs.get("items", []):
        it["_tok"] = _tokens(it["name"])
    for it in aiims.get("items", []):
        it["_tok"] = _tokens(it["name"])
    return {"cghs": cghs, "aiims": aiims, "bhopal": bhopal}


def available() -> bool:
    d = _load()
    return bool(d["cghs"].get("items") or d["aiims"].get("items"))


def _score(q: set[str], tok: set[str]) -> float:
    if not q or not tok:
        return 0.0
    hit = len(q & tok)
    return hit / len(q) * (0.7 + 0.3 * hit / len(tok))


def _public(it: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in it.items() if not k.startswith("_")}


def search(query: str, district: str = "Bhopal", limit: int = 10) -> dict[str, Any]:
    d = _load()
    q = _tokens(query)
    tier = city_tier(district)
    out_c, out_a = [], []
    for it in d["cghs"].get("items", []):
        s = _score(q, it["_tok"])
        if s >= 0.5:
            r = it["rates_inr"].get(tier) or {}
            out_c.append((s, {**_public(it), "tier": tier, "tier_rates_inr": r}))
    for it in d["aiims"].get("items", []):
        s = _score(q, it["_tok"])
        if s >= 0.5:
            out_a.append((s, _public(it)))
    out_c.sort(key=lambda x: -x[0])
    out_a.sort(key=lambda x: -x[0])
    return {
        "query": query,
        "district": district,
        "cghs_city_tier": tier,
        "cghs": [x[1] for x in out_c[:limit]],
        "aiims_bhopal": [x[1] for x in out_a[:limit]],
        "cghs_rules": d["cghs"].get("rules"),
        "disclaimer": (
            "CGHS figures are government reimbursement ceilings for CGHS beneficiaries at empanelled "
            "hospitals (semi-private ward). AIIMS Bhopal figures are that institute's published charges. "
            "Neither is a quote for any other hospital. Confirm with the hospital billing desk."
        ),
    }


def best_match(description: str, district: str = "Bhopal") -> dict[str, Any] | None:
    """Closest CGHS item for a bill line, used only as an informational benchmark."""
    d = _load()
    q = _tokens(description)
    if len(q) < 1:
        return None
    tier = city_tier(district)
    best, best_s = None, 0.0
    for it in d["cghs"].get("items", []):
        s = _score(q, it["_tok"])
        if s > best_s:
            best, best_s = it, s
    if not best or best_s < 0.75:
        return None
    r = best["rates_inr"].get(tier) or {}
    return {"code": best["code"], "name": best["name"], "tier": tier, "match_score": round(best_s, 2),
            "cghs_nabh_inr": r.get("nabh"), "cghs_non_nabh_inr": r.get("non_nabh"),
            "cghs_super_speciality_inr": r.get("super_speciality")}


def bhopal_supplement() -> dict[str, Any]:
    return _load()["bhopal"]


def summary() -> dict[str, Any]:
    d = _load()
    return {
        "cghs_items": len(d["cghs"].get("items", [])),
        "cghs_validation": d["cghs"].get("validation"),
        "aiims_items": len(d["aiims"].get("items", [])),
        "aiims_validation": {k: v for k, v in (d["aiims"].get("validation") or {}).items() if k != "sections"},
        "bhopal_supplement_status": d["bhopal"].get("status"),
    }
