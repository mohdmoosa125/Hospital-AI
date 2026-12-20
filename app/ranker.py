"""Explainable weighted hospital comparison and ranking engine."""

from __future__ import annotations

from typing import Any

from app.estimator import format_interval

DEFAULT_WEIGHTS = {
    "features": 4.0,
    "locality": 3.0,
    "budget": 2.0,
    "distance": 1.0,
}

# Mapping service_key to related department/facility tags for "ask first" grouping
SERVICE_EVIDENCE_HINTS: dict[str, dict[str, list[str]]] = {
    "XR_CHEST_PA": {"facilities": ["Digital X-ray", "Radiology"], "specialties": ["Radiology"]},
    "XR_CHEST_AP_LAT": {"facilities": ["Digital X-ray", "Radiology"], "specialties": ["Radiology"]},
    "XR_KUB_ADULT": {"facilities": ["Digital X-ray", "Radiology"], "specialties": ["Radiology"]},
    "XR_ABDOMEN_3": {"facilities": ["Digital X-ray", "Radiology"], "specialties": ["Radiology"]},
    "CBC": {"facilities": ["Laboratory", "Patient service centre"], "specialties": ["Pathology"]},
    "ECG": {"facilities": ["Echocardiography", "OPD"], "specialties": ["Cardiology"]},
    "ECHO": {"facilities": ["Echocardiography"], "specialties": ["Cardiology"]},
    "USG": {"facilities": ["Ultrasound", "Radiology"], "specialties": ["Radiology"]},
    "OPD": {"facilities": ["OPD"], "specialties": ["General Medicine", "Internal Medicine", "Family Medicine"]},
    "OPD_INTERNAL": {"facilities": ["OPD"], "specialties": ["Internal Medicine", "General Medicine"]},
    "OPD_FAMILY": {"facilities": ["OPD"], "specialties": ["Family Medicine", "General Medicine"]},
    "OPD_NEURO": {"facilities": ["OPD"], "specialties": ["Neurology"]},
}


def _provider_prices_for_service(
    hospital_id: str,
    service_key: str | None,
    prices: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not service_key:
        return []
    return [
        p
        for p in prices
        if p.get("hospital_id") == hospital_id
        and p.get("service_key") == service_key
        and p.get("use_scope") == "provider_scenario"
    ]


def _classify_service_evidence(
    facility: dict[str, Any],
    service_key: str | None,
    prices: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Return ('confirmed' | 'ask_first', matched_prices, evidence_notes)."""
    if not service_key:
        return "confirmed", [], ["General facility comparison (no specific priced service selected)."]

    # Check exact confirmed provider price rows first
    matched = _provider_prices_for_service(facility["hospital_id"], service_key, prices)
    if matched:
        if len(matched) > 1:
            return (
                "confirmed",
                matched,
                [
                    f"{len(matched)} individual clinician fees listed for {service_key} — compare individually, never sum."
                ],
            )
        return "confirmed", matched, [f"Confirmed provider-linked price record ({matched[0]['procedure_id']})."]

    # Check if service_key is actually a specialty name (e.g. Ophthalmology)
    specs = facility.get("specialties") or []
    facs = facility.get("facilities") or []
    if any(s.lower() == service_key.lower() for s in specs):
        return (
            "ask_first",
            [],
            [f"Lists {service_key} specialty, but exact consultation/procedure fee is unconfirmed."],
        )

    # Check related facility/department hints
    hints = SERVICE_EVIDENCE_HINTS.get(service_key, {})
    matched_tags: list[str] = []
    for ftag in hints.get("facilities", []):
        if any(ftag.lower() == x.lower() for x in facs):
            matched_tags.append(ftag)
    for stag in hints.get("specialties", []):
        if any(stag.lower() == x.lower() for x in specs):
            matched_tags.append(stag)

    if matched_tags:
        return (
            "ask_first",
            [],
            [
                f"Lists {', '.join(sorted(set(matched_tags)))}, but exact '{service_key}' availability and price are NOT confirmed. Ask provider first."
            ],
        )

    return (
        "ask_first",
        [],
        [f"No confirmed listing or fee for '{service_key}'. Confirm directly before visiting."],
    )


def _score_group(
    entries: list[dict[str, Any]],
    *,
    requested_features: list[str],
    preferred_locality: str | None,
    budget_cap_inr: float | None,
    weights: dict[str, float],
    distances_km: dict[str, float],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Apply Σ(weight * match) / Σ(active_weights), disabling any criterion lacking comparable data."""
    criteria_status: dict[str, dict[str, Any]] = {}

    # 1. Requested facility features
    w_feat = max(0.0, float(weights.get("features", DEFAULT_WEIGHTS["features"])))
    if not requested_features:
        criteria_status["features"] = {
            "active": False,
            "weight": w_feat,
            "reason": "No facility/specialty features requested.",
        }
    elif w_feat <= 0:
        criteria_status["features"] = {"active": False, "weight": 0.0, "reason": "Weight set to 0."}
    else:
        any_known = any(
            (e["facility"].get("facilities") is not None) or (e["facility"].get("specialties") is not None)
            for e in entries
        )
        if not any_known:
            criteria_status["features"] = {
                "active": False,
                "weight": w_feat,
                "reason": "Feature/specialty listings missing for all candidates in this group.",
            }
        else:
            criteria_status["features"] = {"active": True, "weight": w_feat, "reason": "Fraction of requested features/specialties listed."}

    # 2. Locality match (0/1 coarse match from address locality)
    w_loc = max(0.0, float(weights.get("locality", DEFAULT_WEIGHTS["locality"])))
    if not preferred_locality:
        criteria_status["locality"] = {
            "active": False,
            "weight": w_loc,
            "reason": "No preferred locality selected.",
        }
    elif w_loc <= 0:
        criteria_status["locality"] = {"active": False, "weight": 0.0, "reason": "Weight set to 0."}
    else:
        criteria_status["locality"] = {
            "active": True,
            "weight": w_loc,
            "reason": f"Coarse match against locality '{preferred_locality}' (no GPS required).",
        }

    # 3. Budget fit (upper bound within cap) — only active if ALL candidates have a comparable price!
    w_bud = max(0.0, float(weights.get("budget", DEFAULT_WEIGHTS["budget"])))
    if budget_cap_inr is None:
        criteria_status["budget"] = {
            "active": False,
            "weight": w_bud,
            "reason": "No budget cap specified.",
        }
    elif w_bud <= 0:
        criteria_status["budget"] = {"active": False, "weight": 0.0, "reason": "Weight set to 0."}
    else:
        missing_price = [e["hospital_id"] for e in entries if e["comparable_upper_inr"] is None]
        if missing_price:
            criteria_status["budget"] = {
                "active": False,
                "weight": w_bud,
                "reason": f"Disabled: exact price unknown for {', '.join(missing_price)} (never rank missing prices).",
            }
        else:
            criteria_status["budget"] = {
                "active": True,
                "weight": w_bud,
                "reason": f"Confirmed upper bound ≤ ₹{int(budget_cap_inr)}.",
            }

    # 4. Distance (1 / (1 + km)) — only active if browser sent rounded km AND ALL candidates have coordinates!
    w_dist = max(0.0, float(weights.get("distance", DEFAULT_WEIGHTS["distance"])))
    if not distances_km:
        criteria_status["distance"] = {
            "active": False,
            "weight": w_dist,
            "reason": "Disabled: browser location permission not granted or no distances provided.",
        }
    elif w_dist <= 0:
        criteria_status["distance"] = {"active": False, "weight": 0.0, "reason": "Weight set to 0."}
    else:
        missing_coords = [
            e["hospital_id"]
            for e in entries
            if e["facility"].get("latitude") is None or e["hospital_id"] not in distances_km
        ]
        if missing_coords:
            criteria_status["distance"] = {
                "active": False,
                "weight": w_dist,
                "reason": f"Disabled: verified coordinates unavailable for {', '.join(missing_coords)} (never assign 0 km to null).",
            }
        else:
            criteria_status["distance"] = {
                "active": True,
                "weight": w_dist,
                "reason": "Approximate straight-line distance from browser Haversine: 1 / (1 + km).",
            }

    active_weight_sum = sum(c["weight"] for c in criteria_status.values() if c["active"])
    ranked: list[dict[str, Any]] = []

    req_lower = [f.lower() for f in requested_features]
    for e in entries:
        f = e["facility"]
        hid = e["hospital_id"]
        contributions: list[dict[str, Any]] = []
        weighted_total = 0.0

        if criteria_status["features"]["active"]:
            pool = {
                x.lower()
                for x in (f.get("facilities") or []) + (f.get("specialties") or [])
            }
            matched = [rf for rf in requested_features if rf.lower() in pool]
            val = len(matched) / len(req_lower) if req_lower else 0.0
            pts = criteria_status["features"]["weight"] * val
            weighted_total += pts
            contributions.append(
                {
                    "criterion": "features",
                    "weight": criteria_status["features"]["weight"],
                    "match": round(val, 3),
                    "weighted_points": round(pts, 3),
                    "explanation": f"Matched {len(matched)}/{len(requested_features)} requested tags"
                    + (f" ({', '.join(matched)})" if matched else "."),
                }
            )

        if criteria_status["locality"]["active"]:
            loc = (f.get("locality") or "").lower()
            addr = (f.get("address") or "").lower()
            pref = (preferred_locality or "").lower()
            is_match = 1.0 if (pref and (pref == loc or pref in addr)) else 0.0
            pts = criteria_status["locality"]["weight"] * is_match
            weighted_total += pts
            contributions.append(
                {
                    "criterion": "locality",
                    "weight": criteria_status["locality"]["weight"],
                    "match": is_match,
                    "weighted_points": round(pts, 3),
                    "explanation": f"Matches '{preferred_locality}'." if is_match else f"Located in {f.get('locality') or 'other area'}.",
                }
            )

        if criteria_status["budget"]["active"] and e["comparable_upper_inr"] is not None:
            within = 1.0 if e["comparable_upper_inr"] <= (budget_cap_inr or 0) else 0.0
            pts = criteria_status["budget"]["weight"] * within
            weighted_total += pts
            contributions.append(
                {
                    "criterion": "budget",
                    "weight": criteria_status["budget"]["weight"],
                    "match": within,
                    "weighted_points": round(pts, 3),
                    "explanation": (
                        f"Upper bound ₹{int(e['comparable_upper_inr'])} is within ₹{int(budget_cap_inr or 0)} cap."
                        if within
                        else f"Upper bound ₹{int(e['comparable_upper_inr'])} exceeds ₹{int(budget_cap_inr or 0)} cap."
                    ),
                }
            )

        if criteria_status["distance"]["active"] and hid in distances_km:
            km = max(0.0, float(distances_km[hid]))
            val = 1.0 / (1.0 + km)
            pts = criteria_status["distance"]["weight"] * val
            weighted_total += pts
            contributions.append(
                {
                    "criterion": "distance",
                    "weight": criteria_status["distance"]["weight"],
                    "match": round(val, 3),
                    "weighted_points": round(pts, 3),
                    "explanation": f"~{km:.1f} km straight-line (approximate coordinates).",
                }
            )

        final_score = round(weighted_total / active_weight_sum, 3) if active_weight_sum > 0 else None
        out = dict(e)
        out["score"] = final_score
        out["is_alphabetical_tie"] = active_weight_sum == 0
        out["contributions"] = contributions
        out["distance_km"] = (
            round(float(distances_km[hid]), 1)
            if (f.get("latitude") is not None and hid in distances_km)
            else None
        )
        ranked.append(out)

    if active_weight_sum > 0:
        ranked.sort(key=lambda x: (-(x["score"] or 0.0), x["hospital_name"]))
    else:
        ranked.sort(key=lambda x: x["hospital_name"])

    return ranked, criteria_status


def compare_hospitals(
    hospital_ids: list[str],
    facilities: list[dict[str, Any]],
    prices: list[dict[str, Any]],
    *,
    service_key: str | None = None,
    requested_features: list[str] | None = None,
    preferred_locality: str | None = None,
    budget_cap_inr: float | None = None,
    weights: dict[str, float] | None = None,
    distances_km: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare 2–3 Bhopal hospitals with explainable scores and evidence separation."""
    fac_map = {f["hospital_id"]: f for f in facilities}
    unique_ids: list[str] = []
    for hid in hospital_ids:
        if hid not in fac_map:
            raise ValueError(f"Unknown hospital_id: {hid}")
        if hid not in unique_ids:
            unique_ids.append(hid)

    if len(unique_ids) < 2 or len(unique_ids) > 3:
        raise ValueError("Select 2 or 3 distinct hospitals to compare.")

    # Separate clean weights & distances (only accept positive finite km for geocoded IDs)
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    clean_dist: dict[str, float] = {}
    for hid, km in (distances_km or {}).items():
        if hid in fac_map and fac_map[hid].get("latitude") is not None:
            if isinstance(km, (int, float)) and not isinstance(km, bool) and 0 <= km <= 200:
                clean_dist[hid] = float(km)

    confirmed_group: list[dict[str, Any]] = []
    ask_first_group: list[dict[str, Any]] = []
    missing_evidence: list[dict[str, str]] = []

    for hid in unique_ids:
        f = fac_map[hid]
        bucket, matched_prices, notes = _classify_service_evidence(f, service_key, prices)

        price_options = []
        upper_vals: list[float] = []
        for p in matched_prices:
            typ = p.get("typical_cost")
            mn = p.get("minimum_cost")
            mx = p.get("maximum_cost")
            lo = float(typ) if typ is not None else (float(mn) if mn is not None else None)
            hi = float(typ) if typ is not None else (float(mx) if mx is not None else None)
            if hi is not None:
                upper_vals.append(hi)
            price_options.append(
                {
                    "procedure_id": p["procedure_id"],
                    "procedure_name": p["procedure_name"],
                    "display_cost": format_interval(lo, hi) if lo is not None else "Unknown",
                    "unit": p["unit"],
                    "pricing_type": p["pricing_type"],
                    "source_url": p["source_url"],
                    "source_date": p.get("source_date") or "Date unavailable",
                    "scope_note": p.get("scope_note"),
                      "checked_on": p.get("checked_on"),
                      "confidence": "synthetic" if p.get("verification_status") == "synthetic_demo" else "unrated",
                }
            )

        if not price_options and service_key:
            missing_evidence.append(
                {
                    "hospital_id": hid,
                    "hospital_name": f["hospital_name"],
                    "missing": f"No verified price linked for '{service_key}'.",
                }
            )
        if f.get("latitude") is None:
            missing_evidence.append(
                {
                    "hospital_id": hid,
                    "hospital_name": f["hospital_name"],
                    "missing": f.get("coordinate_review") or "Coordinates unavailable (address map search only).",
                }
            )

        # Comparable upper INR only when there is a single unambiguous price (if multiple clinicians, use max only as conservative bound and flag clearly)
        comparable_upper = max(upper_vals) if upper_vals else None
        entry = {
            "hospital_id": hid,
            "hospital_name": f["hospital_name"],
            "category": f["category"],
            "address": f["address"],
            "locality": f.get("locality"),
            "map_search": f.get("map_search"),
            "coordinate_status": f.get("coordinate_status"),
            "has_coordinates": f.get("latitude") is not None,
            "specialties": f.get("specialties") or [],
            "facilities": f.get("facilities") or [],
            "doctors": f.get("doctors") or [],
            "evidence_group": bucket,
            "price_options": price_options,
            "multiple_clinicians_note": (
                "Multiple clinician fees listed — compare each doctor individually; never sum them."
                if len(price_options) > 1
                else None
            ),
            "comparable_upper_inr": comparable_upper,
            "live_slots": "Unknown (confirm directly)",
            "notes": notes,
            "source_url": f.get("source_url"),
            "attribution": f.get("attribution"),
            "facility": f,
        }
        if bucket == "confirmed":
            confirmed_group.append(entry)
        else:
            ask_first_group.append(entry)

    # Score each group independently
    confirmed_ranked, confirmed_criteria = (
        _score_group(
            confirmed_group,
            requested_features=requested_features or [],
            preferred_locality=preferred_locality,
            budget_cap_inr=budget_cap_inr,
            weights=w,
            distances_km=clean_dist,
        )
        if confirmed_group
        else ([], {})
    )
    ask_first_ranked, ask_first_criteria = (
        _score_group(
            ask_first_group,
            requested_features=requested_features or [],
            preferred_locality=preferred_locality,
            budget_cap_inr=budget_cap_inr,
            weights=w,
            distances_km=clean_dist,
        )
        if ask_first_group
        else ([], {})
    )

    # Strip internal `facility` object before returning JSON
    for item in confirmed_ranked + ask_first_ranked:
        item.pop("facility", None)

    # Separate city-wide context benchmark for service_key — strictly scoped to compared districts (NEVER leak Bhopal ranges to other districts!)
    compared_districts = {
        (fac_map[hid].get("district") or "").lower()
        for hid in unique_ids
        if fac_map[hid].get("district")
    }
    city_context = [
        {
            "procedure_id": p["procedure_id"],
            "procedure_name": p["procedure_name"],
            "district": p.get("district"),
            "location": p.get("location"),
            "display_cost": format_interval(
                float(p["typical_cost"]) if p.get("typical_cost") is not None else p.get("minimum_cost"),
                float(p["typical_cost"]) if p.get("typical_cost") is not None else p.get("maximum_cost"),
            ),
            "unit": p["unit"],
            "source_url": p["source_url"],
            "source_date": p.get("source_date") or "Date unavailable",
            "note": "City-wide single-publisher range (separate context — NOT attributed to any hospital above).",
        }
        for p in prices
        if service_key
        and p.get("service_key") == service_key
        and p.get("use_scope") == "city_scenario"
        and (not p.get("district") or p["district"].lower() in compared_districts)
    ]

    return {
        "service_key": service_key,
        "confirmed_evidence": confirmed_ranked,
        "ask_first": ask_first_ranked,
        "criteria_status": {
            "confirmed_evidence": confirmed_criteria,
            "ask_first": ask_first_criteria,
        },
        "city_context": city_context,
        "missing_evidence": missing_evidence,
        "weights_used": w,
        "disclaimer": (
            "Scores reflect preference match and published evidence only — never clinical quality or 'cheapest' claims. "
            "Appointment slots remain unknown."
        ),
    }
