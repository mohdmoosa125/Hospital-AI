"""Constrained multi-criteria Smart Budget Optimizer for Aarogyam.

Uses ONLY verified catalogue data from SQLite:
- Hard district scoping (never applies Bhopal fees to any other district).
- Hard clinical-suitability & evidence separation: verified provider tariffs
  are ranked separately from city-wide ranges, network listings, and
  unpriced comparable providers.
- Unknown prices NEVER count as zero or 'cheapest'.
- Unknown coordinates NEVER count as 0 km.
- Package + standalone room double-counting is blocked automatically.
- Government schemes are surfaced as verification routes only, NEVER deducted.
"""

from __future__ import annotations

from typing import Any

from app.estimator import (
    BUNDLE_CHECK_CATEGORIES,
    SURGERY_BUNDLE_SERVICE_KEYS,
    _extract_bounds,
    format_inr,
    format_interval,
)
from app.mp_districts import get_district_info
from app.ranker import SERVICE_EVIDENCE_HINTS
from app.schemes_engine import match_schemes

# Base optimization weights (redistributed proportionally if a criterion is inactive)
OPT_WEIGHTS = {
    "cost_fit": 0.40,
    "evidence": 0.25,
    "distance": 0.20,
    "preference": 0.15,
}

CATEGORY_PREF_MAP = {
    "government": ("government", "public", "medical college", "district hospital", "aiims", "civil hospital"),
    "private": ("private", "multispeciality", "multi-speciality", "corporate", "nursing home"),
    "clinic": ("clinic", "opd", "eye", "polyclinic"),
    "diagnostic": ("diagnostic", "lab", "pathology", "imaging", "radiology"),
}

ROOM_MATCH_HINTS = {
    "general": ("general", "mixed", "ward", "bpl-room"),
    "semi_private": ("semi", "twin", "mixed", "bpl-room"),
    "private": ("private", "single", "bpl-private"),
    "icu": ("icu", "intensive", "bpl-icu"),
}


def _category_matches(facility_category: str, pref: str) -> bool:
    if not pref or pref == "any":
        return True
    cat = (facility_category or "").lower()
    tokens = CATEGORY_PREF_MAP.get(pref, ())
    return any(t in cat for t in tokens)


def _select_room_record(
    district_prices: list[dict[str, Any]],
    room_category: str,
) -> dict[str, Any] | None:
    if not room_category:
        return None
    hints = ROOM_MATCH_HINTS.get(room_category.lower(), (room_category.lower(),))
    rooms = [
        p for p in district_prices
        if p.get("category") == "room" and p.get("use_scope") == "city_scenario"
    ]
    for hint in hints:
        for r in rooms:
            blob = f"{r.get('procedure_id','')} {r.get('room_category','')} {r.get('procedure_name','')}".lower()
            if hint in blob:
                return r
    return rooms[0] if rooms else None


def _budget_delta(budget_inr: float, mn: float | None, mx: float | None) -> dict[str, Any]:
    if mn is None or mx is None:
        return {
            "status": "unknown",
            "remaining_min": None,
            "remaining_max": None,
            "shortfall_min": None,
            "shortfall_max": None,
            "display_en": "Cost unavailable — cannot compute remaining budget.",
            "display_hi": "शुल्क उपलब्ध नहीं — शेष बजट की गणना नहीं हो सकी।",
        }
    rem_best = budget_inr - mn
    rem_worst = budget_inr - mx
    if mx <= budget_inr:
        return {
            "status": "within_budget",
            "remaining_min": round(rem_worst, 2),
            "remaining_max": round(rem_best, 2),
            "shortfall_min": 0.0,
            "shortfall_max": 0.0,
            "display_en": f"Estimated remaining: {format_interval(rem_worst, rem_best)} (before unpriced extras).",
            "display_hi": f"अनुमानित शेष राशि: {format_interval(rem_worst, rem_best)} (अतिरिक्त खर्च से पहले)।",
        }
    if mn <= budget_inr < mx:
        sf_max = mx - budget_inr
        return {
            "status": "tight_or_partial",
            "remaining_min": 0.0,
            "remaining_max": round(rem_best, 2),
            "shortfall_min": 0.0,
            "shortfall_max": round(sf_max, 2),
            "display_en": f"Upper end may exceed budget by up to {format_inr(sf_max)}. Lower end leaves {format_inr(rem_best)}.",
            "display_hi": f"अधिकतम सीमा बजट से {format_inr(sf_max)} तक अधिक हो सकती है। न्यूनतम सीमा पर {format_inr(rem_best)} शेष।",
        }
    sf_min = mn - budget_inr
    sf_max = mx - budget_inr
    return {
        "status": "shortfall",
        "remaining_min": 0.0,
        "remaining_max": 0.0,
        "shortfall_min": round(sf_min, 2),
        "shortfall_max": round(sf_max, 2),
        "display_en": f"Potential shortfall of {format_interval(sf_min, sf_max)} against your budget.",
        "display_hi": f"आपके बजट की तुलना में संभावित कमी: {format_interval(sf_min, sf_max)}।",
    }


def optimize_budget(
    *,
    budget_inr: float,
    district: str,
    service_key: str,
    facilities: list[dict[str, Any]],
    prices: list[dict[str, Any]],
    schemes: list[dict[str, Any]],
    max_distance_km: float | None = None,
    facility_preference: str = "any",
    room_category: str = "",
    stay_days: int = 1,
    coverage_info: str = "none",
    age_years: int | None = None,
    household_category: str = "unknown",
    care_need: str = "",
    distances_km: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run constrained multi-criteria optimization for one service in one district."""
    if budget_inr <= 0:
        raise ValueError("Budget must be greater than zero.")
    norm_dist_key = (district or "Bhopal").strip()
    matched_dist = get_district_info(norm_dist_key)
    canonical_district = matched_dist["name"] if matched_dist else norm_dist_key
    norm_pref = (facility_preference or "any").strip().lower()
    norm_room = (room_category or "").strip().lower()
    days = max(1, min(30, int(stay_days or 1)))
    clean_dist: dict[str, float] = {}
    for hid, km in (distances_km or {}).items():
        if isinstance(km, (int, float)) and not isinstance(km, bool) and 0 <= km <= 500:
            clean_dist[hid] = float(km)

    # Strict district scoping
    dist_facilities = [
        f for f in facilities if (f.get("district") or "").lower() == canonical_district.lower()
    ]
    fac_map = {f["hospital_id"]: f for f in dist_facilities}
    dist_prices = [
        p for p in prices
        if (p.get("district") or "").lower() == canonical_district.lower()
        and p.get("use_scope") not in ("audit_only",)
    ]

    # Separate city-wide benchmark & network listings for this service_key
    city_benchmarks = [
        p for p in dist_prices
        if p.get("service_key") == service_key and p.get("use_scope") == "city_scenario"
    ]
    network_listings = [
        p for p in dist_prices
        if p.get("service_key") == service_key and p.get("use_scope") == "listing_only"
    ]
    ref_schedules = [
        p for p in dist_prices
        if p.get("service_key") == service_key and p.get("use_scope") == "reference_only"
    ]

    # Check room addon & package double-counting guard
    is_bundle_service = (
        service_key in SURGERY_BUNDLE_SERVICE_KEYS
        or any(p.get("category") in BUNDLE_CHECK_CATEGORIES for p in city_benchmarks)
    )
    room_addon: dict[str, Any] | None = None
    room_blocked_reason: dict[str, str] | None = None
    room_min = 0.0
    room_max = 0.0
    if norm_room:
        if is_bundle_service:
            room_blocked_reason = {
                "en": "Room stay charge was NOT added on top of this surgical/package service to avoid double-counting. Ask the hospital whether bed rent is included.",
                "hi": "दोहरी गिनती रोकने के लिए इस पैकेज/सर्जरी सेवा पर अलग कमरे का शुल्क नहीं जोड़ा गया। अस्पताल से पूछें कि बेड किराया शामिल है या नहीं।",
            }
        else:
            room_rec = _select_room_record(dist_prices, norm_room)
            if room_rec:
                rmn, rmx, _ = _extract_bounds(room_rec)
                if rmn is not None and rmx is not None:
                    room_min = rmn * days
                    room_max = rmx * days
                    room_addon = {
                        "procedure_id": room_rec["procedure_id"],
                        "procedure_name": room_rec["procedure_name"],
                        "room_category": room_rec.get("room_category") or norm_room,
                        "days": days,
                        "min_cost": room_min,
                        "max_cost": room_max,
                        "display_cost": format_interval(room_min, room_max),
                        "source_url": room_rec.get("source_url"),
                        "source_date": room_rec.get("source_date"),
                        "basis": "city_scenario",
                    }
            else:
                room_blocked_reason = {
                    "en": f"No verified standalone room-rate range published for {canonical_district}. Confirm daily bed charges directly.",
                    "hi": f"{canonical_district} के लिए अलग कमरा किराया श्रेणी उपलब्ध नहीं है। दैनिक बेड शुल्क की सीधे पुष्टि करें।",
                }

    # Build verified provider-linked options for this service
    hints = SERVICE_EVIDENCE_HINTS.get(service_key, {})
    hint_facs = {x.lower() for x in hints.get("facilities", [])}
    hint_specs = {x.lower() for x in hints.get("specialties", [])}

    verified_options: list[dict[str, Any]] = []
    alternative_providers: list[dict[str, Any]] = []
    distance_filtered_out: list[str] = []
    distance_unknown_notes: list[str] = []

    has_any_gps = bool(clean_dist)
    active_weights = dict(OPT_WEIGHTS)
    if not has_any_gps:
        active_weights["distance"] = 0.0
    if norm_pref == "any":
        active_weights["preference"] = 0.0

    for f in dist_facilities:
        hid = f["hospital_id"]
        km = clean_dist.get(hid) if f.get("latitude") is not None else None
        if max_distance_km is not None and has_any_gps:
            if km is not None and km > max_distance_km:
                distance_filtered_out.append(f["hospital_name"])
                continue
            if km is None:
                distance_unknown_notes.append(f["hospital_name"])

        matched_prices = [
            p for p in dist_prices
            if p.get("hospital_id") == hid
            and p.get("service_key") == service_key
            and p.get("use_scope") == "provider_scenario"
        ]
        pref_ok = _category_matches(f.get("category", ""), norm_pref)
        if matched_prices:
            # Never sum multiple clinicians at one hospital — pick lowest/highest range envelope & list individually
            lows, highs = [], []
            for p in matched_prices:
                mn, mx, _ = _extract_bounds(p)
                if mn is not None:
                    lows.append(mn)
                if mx is not None:
                    highs.append(mx)
            pmin = min(lows) if lows else None
            pmax = max(highs) if highs else None
            tot_min = (pmin + room_min) if (pmin is not None and room_addon) else pmin
            tot_max = (pmax + room_max) if (pmax is not None and room_addon) else pmax
            delta = _budget_delta(budget_inr, tot_min, tot_max)

            # Compute normalized multi-criteria score (only over active criteria)
            w_sum = 0.0
            score_num = 0.0
            reasons_en: list[str] = []
            reasons_hi: list[str] = []

            if tot_max is not None:
                w = active_weights["cost_fit"]
                w_sum += w
                if tot_max <= budget_inr:
                    c_fit = 0.65 + 0.35 * max(0.0, 1.0 - (tot_max / budget_inr))
                    reasons_en.append(f"Within budget ({format_interval(tot_min, tot_max)} vs {format_inr(budget_inr)}).")
                    reasons_hi.append(f"बजट के भीतर ({format_interval(tot_min, tot_max)} बनाम {format_inr(budget_inr)})।")
                else:
                    over_ratio = (tot_max - budget_inr) / max(budget_inr, 1.0)
                    c_fit = max(0.0, 0.55 - 0.55 * min(1.0, over_ratio))
                    reasons_en.append(f"Exceeds budget cap on upper bound ({format_interval(tot_min, tot_max)}).")
                    reasons_hi.append(f"अधिकतम सीमा बजट से अधिक है ({format_interval(tot_min, tot_max)})।")
                score_num += w * c_fit

            # Evidence strength (1.0 for verified provider tariff)
            w_ev = active_weights["evidence"]
            w_sum += w_ev
            score_num += w_ev * 1.0
            reasons_en.append("Verified provider-linked fee record.")
            reasons_hi.append("सत्यापित अस्पताल/प्रदाता शुल्क रिकॉर्ड।")

            if km is not None and active_weights["distance"] > 0:
                w_d = active_weights["distance"]
                w_sum += w_d
                d_fit = 1.0 / (1.0 + (km / 5.0))
                score_num += w_d * d_fit
                reasons_en.append(f"~{km:.1f} km away (verified approximate coordinates).")
                reasons_hi.append(f"लगभग {km:.1f} किमी दूर (सत्यापित अनुमानित निर्देशांक)।")
            elif max_distance_km is not None:
                reasons_en.append("Distance unverified (address-only coordinates).")
                reasons_hi.append("दूरी असत्यापित (केवल पता उपलब्ध)।")

            if active_weights["preference"] > 0:
                w_p = active_weights["preference"]
                w_sum += w_p
                score_num += w_p * (1.0 if pref_ok else 0.25)
                if pref_ok:
                    reasons_en.append(f"Matches preferred type ({f.get('category')}).")
                    reasons_hi.append(f"पसंदीदा प्रकार ({f.get('category')}) से मेल खाता है।")
                else:
                    reasons_en.append(f"Different type ({f.get('category')}) shown for transparency.")
                    reasons_hi.append(f"पारदर्शिता हेतु अलग प्रकार ({f.get('category')}) भी दिखाया गया।")

            if len(matched_prices) > 1:
                reasons_en.append(f"{len(matched_prices)} clinician fees listed — choose one doctor, never sum.")
                reasons_hi.append(f"{len(matched_prices)} डॉक्टर शुल्क सूचीबद्ध — केवल एक चुनें, जोड़ें नहीं।")
            if room_addon:
                reasons_en.append(f"Includes standalone {room_addon['room_category']} city room range × {days}d.")
                reasons_hi.append(f"अलग से {room_addon['room_category']} कमरा रेंज × {days} दिन शामिल।")

            verified_options.append({
                "option_type": "verified_provider",
                "hospital_id": hid,
                "name": f["hospital_name"],
                "category": f.get("category"),
                "locality": f.get("locality"),
                "address": f.get("address"),
                "distance_km": round(km, 1) if km is not None else None,
                "preference_match": pref_ok,
                "service_min": pmin,
                "service_max": pmax,
                "total_min": tot_min,
                "total_max": tot_max,
                "display_cost": format_interval(tot_min, tot_max) if tot_min is not None else "Unknown",
                "service_display_cost": format_interval(pmin, pmax) if pmin is not None else "Unknown",
                "includes_room_city_range": bool(room_addon),
                "within_budget": delta["status"] == "within_budget",
                "budget_delta": delta,
                "score": round(score_num / w_sum, 3) if w_sum > 0 else 0.0,
                "reasons_en": reasons_en,
                "reasons_hi": reasons_hi,
                "clinician_count": len(matched_prices),
                "source_url": matched_prices[0].get("source_url") or f.get("source_url"),
                "source_date": matched_prices[0].get("source_date"),
                "map_search": f.get("map_search"),
                "procedure_id": matched_prices[0]["procedure_id"],
            })
        else:
            # Comparable alternative provider (matching specialty/facility hint, fee unconfirmed)
            fspecs = {x.lower() for x in (f.get("specialties") or [])}
            ffacs = {x.lower() for x in (f.get("facilities") or [])}
            matches_service_tag = (
                service_key.lower() in fspecs
                or bool(hint_facs & ffacs)
                or bool(hint_specs & fspecs)
            )
            if matches_service_tag and (pref_ok or norm_pref == "any"):
                alternative_providers.append({
                    "option_type": "ask_first",
                    "hospital_id": hid,
                    "name": f["hospital_name"],
                    "category": f.get("category"),
                    "locality": f.get("locality"),
                    "address": f.get("address"),
                    "distance_km": round(km, 1) if km is not None else None,
                    "display_cost": "Fee unconfirmed — ask directly",
                    "reason_en": f"Lists matching department/specialty for {service_key}, but exact branch fee is not published. Never treated as ₹0.",
                    "reason_hi": f"{service_key} से जुड़ा विभाग/विशेषज्ञता उपलब्ध है, पर सटीक शुल्क प्रकाशित नहीं है। इसे ₹0 नहीं माना जाता।",
                    "source_url": f.get("source_url"),
                    "map_search": f.get("map_search"),
                })

    # Add network lab listing_only alternatives (strictly separate, never summed or marked cheapest)
    listing_alternatives = []
    for lp in network_listings:
        mn, mx, _ = _extract_bounds(lp)
        tot_min = (mn + room_min) if (mn is not None and room_addon) else mn
        tot_max = (mx + room_max) if (mx is not None and room_addon) else mx
        listing_alternatives.append({
            "option_type": "network_listing",
            "hospital_id": None,
            "name": lp.get("provider_name") or lp["procedure_name"],
            "category": "Network Lab Listing",
            "locality": canonical_district,
            "distance_km": None,
            "total_min": tot_min,
            "total_max": tot_max,
            "display_cost": format_interval(mn, mx) if mn is not None else "Unknown",
            "within_budget": (tot_max <= budget_inr) if tot_max is not None else None,
            "budget_delta": _budget_delta(budget_inr, tot_min, tot_max),
            "reason_en": "Published network listing snapshot — confirm exact branch address and fee before visiting.",
            "reason_hi": "प्रकाशित नेटवर्क लिस्टिंग — जाने से पहले सटीक शाखा पता और शुल्क की पुष्टि करें।",
            "source_url": lp.get("source_url"),
            "source_date": lp.get("source_date"),
            "procedure_id": lp["procedure_id"],
        })

    # Sort verified options: preferred + within-budget first via composite score
    verified_options.sort(key=lambda x: (-x["score"], x["total_max"] if x["total_max"] is not None else 1e12, x["name"]))
    alternative_providers.sort(key=lambda x: (x["distance_km"] if x["distance_km"] is not None else 1e9, x["name"]))

    # City-wide standalone benchmark option (if available)
    city_benchmark_summary = None
    if city_benchmarks:
        cb = city_benchmarks[0]
        cmn, cmx, _ = _extract_bounds(cb)
        tot_min = (cmn + room_min) if (cmn is not None and room_addon) else cmn
        tot_max = (cmx + room_max) if (cmx is not None and room_addon) else cmx
        city_benchmark_summary = {
            "procedure_id": cb["procedure_id"],
            "procedure_name": cb["procedure_name"],
            "service_display_cost": format_interval(cmn, cmx) if cmn is not None else "Unknown",
            "total_min": tot_min,
            "total_max": tot_max,
            "display_cost": format_interval(tot_min, tot_max) if tot_min is not None else "Unknown",
            "budget_delta": _budget_delta(budget_inr, tot_min, tot_max),
            "source_url": cb.get("source_url"),
            "source_date": cb.get("source_date"),
            "note_en": "Separate single-publisher city range (not attributed to one hospital).",
            "note_hi": "अलग से प्रकाशित शहर-स्तरीय रेंज (किसी एक अस्पताल का शुल्क नहीं)।",
        }

    # Overall top estimated expense range & budget status
    primary_estimate = None
    if verified_options:
        top = verified_options[0]
        primary_estimate = {
            "basis": "verified_provider",
            "label": top["name"],
            "min": top["total_min"],
            "max": top["total_max"],
            "display": top["display_cost"],
            "budget_delta": top["budget_delta"],
        }
    elif city_benchmark_summary:
        primary_estimate = {
            "basis": "city_scenario",
            "label": f"{canonical_district} city range",
            "min": city_benchmark_summary["total_min"],
            "max": city_benchmark_summary["total_max"],
            "display": city_benchmark_summary["display_cost"],
            "budget_delta": city_benchmark_summary["budget_delta"],
        }
    elif listing_alternatives and listing_alternatives[0]["total_min"] is not None:
        la = listing_alternatives[0]
        primary_estimate = {
            "basis": "listing_only",
            "label": la["name"],
            "min": la["total_min"],
            "max": la["total_max"],
            "display": la["display_cost"],
            "budget_delta": la["budget_delta"],
        }

    # Relevant government schemes (NEVER auto-deducted!)
    scheme_result = match_schemes(
        schemes,
        state="MP",
        age_years=age_years,
        household_category=household_category,
        care_need=care_need,
        existing_cover=coverage_info if coverage_info in ("pmjay_card", "cghs", "private", "none") else "none",
    )
    relevant_schemes = [
        s for s in scheme_result["matches"] if s["match_status"] in ("possible_match", "verify_officially")
    ]

    # Possible additional expenses checklist
    possible_extras = [
        {"en": "Registration / OPD card & file fees", "hi": "रजिस्ट्रेशन / OPD कार्ड शुल्क"},
        {"en": "Medicines, consumables & surgical disposables", "hi": "दवाइयाँ और चिकित्सा सामग्री"},
        {"en": "Doctor-ordered follow-up diagnostics or repeat tests", "hi": "डॉक्टर द्वारा सुझाई अतिरिक्त या दोबारा जाँच"},
        {"en": "Anaesthesia, OT, nursing, monitor & oxygen charges (for inpatient/surgery)", "hi": "एनेस्थीसिया, ओटी, नर्सिंग व ऑक्सीजन शुल्क (भर्ती/सर्जरी हेतु)"},
        {"en": "Transport, meals & attendant stay", "hi": "यात्रा, भोजन और अटेंडेंट खर्च"},
    ]
    if room_addon:
        possible_extras.append({
            "en": f"Extra stay days beyond {days} day(s) ({room_addon['room_category']})",
            "hi": f"{days} दिन से अधिक रुकने पर अतिरिक्त कमरा शुल्क",
        })

    affordable_verified = [o for o in verified_options if o["within_budget"]]

    return {
        "inputs": {
            "budget_inr": budget_inr,
            "budget_display": format_inr(budget_inr),
            "district": canonical_district,
            "service_key": service_key,
            "max_distance_km": max_distance_km,
            "facility_preference": norm_pref,
            "room_category": norm_room,
            "stay_days": days,
            "coverage_info": coverage_info,
        },
        "weights_active": {k: round(v, 2) for k, v in active_weights.items()},
        "has_gps_distances": has_any_gps,
        "primary_estimate": primary_estimate,
        "room_addon": room_addon,
        "room_blocked_reason": room_blocked_reason,
        "affordable_options": affordable_verified,
        "verified_options": verified_options,
        "city_benchmark": city_benchmark_summary,
        "alternative_providers": alternative_providers[:8],
        "listing_alternatives": listing_alternatives,
        "reference_schedules": [
            {
                "procedure_id": r["procedure_id"],
                "procedure_name": r["procedure_name"],
                "provider_category": r.get("provider_category"),
                "display_cost": format_interval(*_extract_bounds(r)[:2]),
                "source_url": r.get("source_url"),
                "source_date": r.get("source_date"),
            }
            for r in ref_schedules
        ],
        "distance_filtered_out_count": len(distance_filtered_out),
        "distance_unknown_count": len(distance_unknown_notes),
        "possible_extras": possible_extras,
        "relevant_schemes": relevant_schemes,
        "clinical_safety_note_en": (
            "Optimization ranks published fee fit, evidence strength, distance, and preferences only. "
            "Never compromise clinical suitability for lower cost, and never treat estimates as guaranteed savings. "
            "Government scheme benefits are NOT deducted until officially approved."
        ),
        "clinical_safety_note_hi": (
            "यह अनुकूलन केवल प्रकाशित शुल्क, प्रमाण स्तर, दूरी और आपकी प्राथमिकताओं के आधार पर विकल्प दिखाता है। "
            "कम खर्च के लिए चिकित्सकीय उपयुक्तता से समझौता न करें और इसे गारंटीड बचत न मानें। "
            "आधिकारिक स्वीकृति से पहले सरकारी योजना लाभ घटाए नहीं जाते।"
        ),
    }
