"""Scope-filtered interval arithmetic cost estimator with strict V2 guardrails."""

from __future__ import annotations

from typing import Any

BHOPAL_LOCATION = "Bhopal, Madhya Pradesh"

# Strict whitelist: ONLY these use_scope values can contribute to numeric totals.
TOTALABLE_SCOPES = {"city_scenario", "provider_scenario"}

# Evidence strength ordering (most specific to least specific)
EVIDENCE_BADGES = {
    "published_tariff": ("provider_tariff", "Provider published tariff"),
    "booking_listing": ("named_listing", "Named clinician / booking listing"),
    "published_city_estimate": ("city_range", "Single-publisher city range"),
    "government_reimbursement": ("reference_rate", "Government reference schedule (dated)"),
}

# Packages & surgical bundles that must NEVER be summed with a standalone room/bed charge
BUNDLE_CHECK_CATEGORIES = {"treatment_package"}
SURGERY_BUNDLE_SERVICE_KEYS = {"APP", "HERNIA", "CHOLE", "CHOLE_LAP", "APP_OPEN", "APP_LAP",
                               "CHOLE_OPEN_N", "CHOLE_OPEN_Y", "CHOLE_LAP_N", "CHOLE_LAP_Y",
                               "DEL_V", "DEL_C", "CATARACT"}

BILLING_DESK_QUESTIONS: dict[str, dict[str, str]] = {
    "default": {
        "en": "Is this fee current, and are GST, consumables, or registration charges separate?",
        "hi": "क्या यह शुल्क वर्तमान है, और क्या रजिस्ट्रेशन, दवा या अन्य शुल्क अलग हैं?",
    },
    "XR_CHEST_PA": {
        "en": "Is the radiologist's written report and digital film included in the X-ray fee?",
        "hi": "क्या रिपोर्ट शुल्क में शामिल है? क्या फिल्म या डिजिटल कॉपी का अतिरिक्त चार्ज है?",
    },
    "XR_CHEST_AP_LAT": {
        "en": "Does this price cover both AP and lateral views plus the radiologist report?",
        "hi": "क्या इस शुल्क में AP और लेटरल दोनों व्यू तथा रिपोर्ट शामिल हैं?",
    },
    "CBC": {
        "en": "How many parameters are included, and is home/branch sample collection extra?",
        "hi": "इसमें कितने पैरामीटर शामिल हैं, और क्या सैंपल कलेक्शन का शुल्क अलग है?",
    },
    "OPD": {
        "en": "Does the consultation fee differ by doctor, and how many days is follow-up valid?",
        "hi": "क्या डॉक्टर के अनुसार शुल्क बदलता है, और फॉलो-अप कितने दिन मान्य है?",
    },
    "OPD_INTERNAL": {
        "en": "Please confirm this specific doctor's in-person fee and registration charge.",
        "hi": "कृपया इस विशेष डॉक्टर की परामर्श फीस और रजिस्ट्रेशन शुल्क की पुष्टि करें।",
    },
    "treatment_package": {
        "en": "Which room class, medicines, implants, diagnostics, and stay days are included in the package?",
        "hi": "पैकेज में कौन सा कमरा, दवाइयाँ, जाँच, और कितने दिन का स्टे शामिल है?",
    },
    "procedure": {
        "en": "Is this a standalone surgeon/procedure fee or an all-inclusive stay package? Ask about anaesthesia, OT, bed, and medicines.",
        "hi": "क्या यह केवल सर्जरी का शुल्क है या पूरा पैकेज? एनेस्थीसिया, ओटी, बेड और दवाओं के बारे में पूछें।",
    },
    "room": {
        "en": "Confirm what nursing, RMO, diet, oxygen, or monitor charges are billed separately from bed rent.",
        "hi": "पुष्टि करें कि बेड किराए के अलावा नर्सिंग, डॉक्टर विज़िट, डाइट या मॉनिटर चार्ज अलग तो नहीं हैं।",
    },
}


def format_inr(value: float | int) -> str:
    """Format INR with Indian grouping (e.g. 50000 -> ₹50,000)."""
    n = int(round(value))
    s = str(abs(n))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        s = ",".join(groups) + "," + last3
    return f"-₹{s}" if n < 0 else f"₹{s}"


def format_interval(mn: float | None, mx: float | None) -> str | None:
    if mn is None or mx is None:
        return None
    if mn == mx:
        return format_inr(mn)
    return f"{format_inr(mn)}–{format_inr(mx)}"


def _extract_bounds(record: dict[str, Any]) -> tuple[float | None, float | None, str]:
    typ = record.get("typical_cost")
    mn = record.get("minimum_cost")
    mx = record.get("maximum_cost")
    if typ is not None:
        return float(typ), float(typ), "fixed"
    if mn is not None and mx is not None:
        return float(mn), float(mx), "range"
    return None, None, "unknown"


def _billing_question(record: dict[str, Any]) -> dict[str, str]:
    sk = record.get("service_key", "")
    cat = record.get("category", "")
    if sk in BILLING_DESK_QUESTIONS:
        return BILLING_DESK_QUESTIONS[sk]
    if cat in BILLING_DESK_QUESTIONS:
        return BILLING_DESK_QUESTIONS[cat]
    return BILLING_DESK_QUESTIONS["default"]


def _evidence_meta(record: dict[str, Any]) -> dict[str, Any]:
    if record.get("verification_status") == "conflicting_snapshots":
        badge_key, badge_label = "conflict", "Conflicting snapshot — recheck (excluded)"
    elif record.get("use_scope") == "listing_only":
        badge_key, badge_label = "network_listing", "Network listing — branch unverified"
    elif record.get("use_scope") == "reference_only":
        if record.get("location") != BHOPAL_LOCATION:
            badge_key, badge_label = "out_of_city", "Out-of-city reference only"
        else:
            badge_key, badge_label = "reference_rate", "Government reference schedule (dated)"
    else:
        badge_key, badge_label = EVIDENCE_BADGES.get(
            record.get("pricing_type", ""), ("unknown", "Evidence unverified")
        )
    return {
        "badge_key": badge_key,
        "badge_label": badge_label,
        "source_url": record.get("source_url"),
        "source_date": record.get("source_date"),
        "source_date_display": record.get("source_date") or "Date unavailable",
        "checked_on": record.get("checked_on"),
        "confidence": "synthetic" if record.get("verification_status") == "synthetic_demo" else "unrated",
        "verification_status": record.get("verification_status"),
        "use_scope": record.get("use_scope"),
        "reuse_status": record.get("reuse_status"),
    }


def compute_estimate(
    lines: list[dict[str, Any]],
    price_map: dict[str, dict[str, Any]],
    *,
    location: str = BHOPAL_LOCATION,
    scenario_type: str = "auto",
    hospital_id: str | None = None,
    room_category: str | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Compute a strictly guarded, source-backed cost estimate.

    Raises ValueError on unknown procedure_id or invalid quantity (route converts to 422).
    When strict=True, raises ValueError on location/use_scope/conflict/overlap violations too.
    """
    if not lines:
        return {
            "location": location,
            "scenario_type": None,
            "items": [],
            "excluded_lines": [],
            "reference_items": [],
            "listing_items": [],
            "unresolved_items": [],
            "subtotal": None,
            "is_partial": False,
            "has_blocks": False,
            "warnings": [],
            "questions_to_ask": [],
            "unknown_extras_prompt": [
                {"en": "Medicines & consumables", "hi": "दवाइयाँ और अन्य सामग्री"},
                {"en": "Additional doctor-ordered diagnostics", "hi": "अतिरिक्त जाँच"},
                {"en": "Transport & travel", "hi": "यात्रा और परिवहन"},
                {"en": "Follow-up visits & extra bed days", "hi": "फॉलो-अप और अतिरिक्त बेड दिन"},
            ],
        }

    # Pre-validate IDs & quantities
    resolved: list[tuple[dict[str, Any], int]] = []
    for line in lines:
        pid = line.get("procedure_id")
        qty = line.get("qty", 1)
        if not pid or pid not in price_map:
            raise ValueError(f"Unknown procedure_id: {pid}")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 365:
            raise ValueError(f"Invalid qty for {pid}: must be integer 1..365")
        resolved.append((price_map[pid], qty))

    items: list[dict[str, Any]] = []
    excluded_lines: list[dict[str, Any]] = []
    reference_items: list[dict[str, Any]] = []
    listing_items: list[dict[str, Any]] = []
    unresolved_items: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    questions: list[dict[str, str]] = []
    seen_questions: set[str] = set()

    def _add_question(q: dict[str, str]) -> None:
        if q["en"] not in seen_questions:
            seen_questions.add(q["en"])
            questions.append(q)

    def _exclude(rec: dict[str, Any], qty: int, reason_code: str, msg_en: str, msg_hi: str) -> None:
        mn, mx, kind = _extract_bounds(rec)
        entry = {
            "procedure_id": rec["procedure_id"],
            "procedure_name": rec["procedure_name"],
            "service_key": rec["service_key"],
            "hospital_id": rec.get("hospital_id"),
            "qty": qty,
            "unit": rec["unit"],
            "location": rec["location"],
            "use_scope": rec["use_scope"],
            "unit_display": format_interval(mn, mx) if mn is not None else "Unknown",
            "reason_code": reason_code,
            "reason_en": msg_en,
            "reason_hi": msg_hi,
            "evidence": _evidence_meta(rec),
        }
        excluded_lines.append(entry)
        if strict:
            raise ValueError(msg_en)

    # First pass: classify non-totalable scopes, out-of-city, conflicts
    eligible: list[tuple[dict[str, Any], int]] = []
    for rec, qty in resolved:
        scope = rec["use_scope"]

        # 1. Location mismatch (e.g. Delhi AIIMS room in Bhopal estimate)
        if rec["location"] != location:
            _exclude(
                rec,
                qty,
                "location_mismatch",
                f"Rejected: {rec['procedure_id']} is from {rec['location']}, not {location}.",
                f"अस्वीकृत: {rec['procedure_id']} {rec['location']} का रिकॉर्ड है, {location} का नहीं।",
            )
            continue

        # 2. Conflicting snapshot / audit_only (e.g. BPL-1MG-PA)
        if scope == "audit_only" or rec.get("verification_status") == "conflicting_snapshots":
            _exclude(
                rec,
                qty,
                "conflicting_snapshot",
                f"Excluded for recheck: {rec['procedure_id']} has conflicting snapshots (opened ₹294 vs indexed ₹280, branch unknown).",
                f"पुनः जांच के लिए हटाया गया: {rec['procedure_id']} के स्रोतों में विरोधाभास है (₹294 बनाम ₹280)।",
            )
            continue

        # 3. Network listing_only (e.g. CBC network snapshots with null hospital_id)
        if scope == "listing_only":
            mn, mx, _ = _extract_bounds(rec)
            listing_items.append(
                {
                    "procedure_id": rec["procedure_id"],
                    "procedure_name": rec["procedure_name"],
                    "provider_name": rec.get("provider_name"),
                    "display_cost": format_interval(mn, mx) if mn is not None else "Unknown",
                    "scope_note": rec.get("scope_note"),
                    "evidence": _evidence_meta(rec),
                }
            )
            _exclude(
                rec,
                qty,
                "listing_only",
                f"Excluded from totals: {rec['procedure_id']} is a network listing snapshot with no verified branch fee.",
                f"कुल राशि से बाहर: {rec['procedure_id']} नेटवर्क लिस्टिंग है, शाखा शुल्क सत्यापित नहीं है।",
            )
            continue

        # 4. Government / reference_only (CGHS, PM-JAY, etc.) — keep in separate reference panel
        if scope == "reference_only":
            mn, mx, _ = _extract_bounds(rec)
            reference_items.append(
                {
                    "procedure_id": rec["procedure_id"],
                    "procedure_name": rec["procedure_name"],
                    "provider_category": rec.get("provider_category"),
                    "source_code": rec.get("source_code"),
                    "room_category": rec.get("room_category"),
                    "unit": rec["unit"],
                    "display_cost": format_interval(mn, mx) if mn is not None else "Unknown",
                    "scope_note": rec.get("scope_note"),
                    "evidence": _evidence_meta(rec),
                }
            )
            _exclude(
                rec,
                qty,
                "reference_only",
                f"Reference only: {rec['procedure_id']} ({rec.get('provider_category')}) is a dated reimbursement/reference rate and cannot be summed or deducted from patient budgets.",
                f"केवल संदर्भ: {rec['procedure_id']} सरकारी संदर्भ दर है; इसे बिल में जोड़ा या घटाया नहीं जा सकता।",
            )
            continue

        # 5. Strictly whitelist TOTALABLE_SCOPES
        if scope not in TOTALABLE_SCOPES:
            _exclude(
                rec,
                qty,
                "disallowed_scope",
                f"Excluded: use_scope '{scope}' is not permitted in estimator totals.",
                f"बाहर रखा गया: '{scope}' अनुमान के योग में अनुमत नहीं है।",
            )
            continue

        eligible.append((rec, qty))

    # Determine active scenario_type (city_scenario vs provider_scenario separation!)
    active_scenario: str | None = None
    if scenario_type in TOTALABLE_SCOPES:
        active_scenario = scenario_type
    elif eligible:
        # Auto-pick based on first eligible record (prefer provider_scenario if hospital_id passed)
        if hospital_id and any(r["use_scope"] == "provider_scenario" for r, _ in eligible):
            active_scenario = "provider_scenario"
        else:
            active_scenario = eligible[0][0]["use_scope"]

    # Check if reference_only package (like PMJAY-Y-SG017A) was requested alongside a room line!
    has_reference_package = any(
        (price_map[ref["procedure_id"]]["category"] in BUNDLE_CHECK_CATEGORIES)
        or (price_map[ref["procedure_id"]]["service_key"] in SURGERY_BUNDLE_SERVICE_KEYS)
        for ref in reference_items
    )

    # Check scenario separation, provider match, room filter, duplicates, overlaps
    seen_pids: set[str] = set()
    seen_service_provider: set[tuple[str, str | None]] = set()
    seen_service_keys: set[str] = set()
    selected_rooms: list[str] = []
    has_package_or_bundle = has_reference_package
    active_provider_id: str | None = hospital_id

    # Pre-scan eligible lines for any treatment_package or bundle-check surgery
    for rec, _ in eligible:
        if (
            rec["category"] in BUNDLE_CHECK_CATEGORIES
            or rec["service_key"] in SURGERY_BUNDLE_SERVICE_KEYS
        ):
            has_package_or_bundle = True

    subtotal_min = 0.0
    subtotal_max = 0.0
    has_priced_item = False
    is_partial = False

    for rec, qty in eligible:
        pid = rec["procedure_id"]
        sk = rec["service_key"]
        cat = rec["category"]
        scope = rec["use_scope"]
        rec_hid = rec.get("hospital_id")

        # Separate city_scenario from provider_scenario
        if active_scenario and scope != active_scenario:
            _exclude(
                rec,
                qty,
                "scenario_mismatch",
                f"Blocked: cannot mix '{scope}' ({pid}) into a '{active_scenario}' total. View city ranges and provider tariffs separately.",
                f"रोका गया: '{scope}' ({pid}) को '{active_scenario}' के योग में नहीं मिलाया जा सकता। दोनों को अलग देखें।",
            )
            continue

        # Provider mismatch inside provider_scenario (never sum fees from two different providers silently)
        if active_scenario == "provider_scenario":
            if active_provider_id is None and rec_hid is not None:
                active_provider_id = rec_hid
            elif active_provider_id is not None and rec_hid != active_provider_id:
                _exclude(
                    rec,
                    qty,
                    "provider_mismatch",
                    f"Blocked: {pid} belongs to {rec_hid}, not {active_provider_id}. Create separate estimates per hospital.",
                    f"रोका गया: {pid} अस्पताल {rec_hid} का है, {active_provider_id} का नहीं। अलग अनुमान बनाएं।",
                )
                continue

        # Optional room_category filter check
        if room_category and rec.get("room_category") and rec["room_category"].lower() != room_category.lower():
            _exclude(
                rec,
                qty,
                "room_category_mismatch",
                f"Blocked: {pid} is for '{rec['room_category']}' room, which differs from selected '{room_category}'.",
                f"रोका गया: {pid} '{rec['room_category']}' कमरे के लिए है, चुने गए '{room_category}' से अलग है।",
            )
            continue

        # Duplicate procedure_id
        if pid in seen_pids:
            _exclude(
                rec,
                qty,
                "duplicate_line",
                f"Blocked duplicate: {pid} is already included. Adjust quantity instead of adding twice.",
                f"डुप्लिकेट रोका गया: {pid} पहले से शामिल है। दो बार जोड़ने के बजाय मात्रा बदलें।",
            )
            continue

        # Alternative clinician / competing service_key (e.g. H14 four OPD_INTERNAL clinicians!)
        # Distinct diagnostic tests (e.g. MRI brain + MRI knee) are separate items, not alternatives;
        # an identical procedure_id is already blocked above as duplicate_line.
        if cat != "diagnostic" and ((sk, rec_hid) in seen_service_provider or sk in seen_service_keys):
            _exclude(
                rec,
                qty,
                "alternative_service_conflict",
                f"Blocked alternative: cannot sum multiple options for '{sk}' ({pid}). Choose one clinician/option only.",
                f"विकल्प विरोध रोका गया: '{sk}' ({pid}) के एक से अधिक विकल्प जोड़े नहीं जा सकते। केवल एक चुनें।",
            )
            continue

        # Package + room / surgery bundle double-counting guard
        if cat == "room" and has_package_or_bundle:
            _exclude(
                rec,
                qty,
                "package_room_overlap",
                f"Blocked double counting: cannot add room charge ({pid}) on top of a surgical/delivery/government package without itemized evidence confirming room rent is separate.",
                f"दोहरी गिनती रोकी गई: पैकेज या सर्जरी के साथ अलग कमरे का शुल्क ({pid}) बिना लिखित पुष्टि के नहीं जोड़ा जा सकता।",
            )
            continue

        # Multiple overlapping room classes
        if cat == "room" and selected_rooms:
            _exclude(
                rec,
                qty,
                "overlapping_room",
                f"Blocked overlapping rooms: cannot combine {pid} with {', '.join(selected_rooms)}. Choose one room class.",
                f"कमरे का ओवरलैप रोका गया: {pid} को {', '.join(selected_rooms)} के साथ नहीं जोड़ा जा सकता।",
            )
            continue

        # Emergency room warning (never use for emergency navigation!)
        if sk == "ER_BASE":
            warnings.append(
                {
                    "en": "Emergency department charge is a base visit reference only (medicines, tests, procedures extra). For any active emergency, call 112 immediately.",
                    "hi": "इमरजेंसी शुल्क केवल प्रारंभिक संदर्भ है (दवा, जाँच और प्रक्रियाएं अलग)। किसी भी आपातस्थिति में तुरंत 112 पर कॉल करें।",
                }
            )

        # Add valid item
        mn, mx, kind = _extract_bounds(rec)
        seen_pids.add(pid)
        seen_service_provider.add((sk, rec_hid))
        seen_service_keys.add(sk)
        if cat == "room":
            selected_rooms.append(pid)

        q = _billing_question(rec)
        _add_question(q)

        if mn is None or mx is None:
            is_partial = True
            unresolved_items.append(
                {
                    "procedure_id": pid,
                    "procedure_name": rec["procedure_name"],
                    "reason_en": "Published price missing/unknown.",
                    "reason_hi": "प्रकाशित शुल्क उपलब्ध नहीं है।",
                }
            )
            line_min = None
            line_max = None
        else:
            line_min = mn * qty
            line_max = mx * qty
            subtotal_min += line_min
            subtotal_max += line_max
            has_priced_item = True

        # Add explicit standalone caveats
        if sk == "OPD" and rec_hid == "H12":
            warnings.append(
                {
                    "en": "R.K. Hospital standard OPD (₹500) is included only if billed separately from diagnostic studies.",
                    "hi": "आर.के. हॉस्पिटल की ओपीडी फीस (₹500) केवल तब लागू होगी जब यह जाँच से अलग ली जाए।",
                }
            )
        if cat == "procedure" and sk in SURGERY_BUNDLE_SERVICE_KEYS:
            warnings.append(
                {
                    "en": f"{rec['procedure_name']} is shown as a standalone scenario. Confirm whether room, anaesthesia, implants, and medicines are bundled.",
                    "hi": f"{rec['procedure_name']} को अलग अनुमान के रूप में दिखाया गया है। कमरा, दवा और एनेस्थीसिया के बारे में पुष्टि करें।",
                }
            )

        items.append(
            {
                "procedure_id": pid,
                "service_key": sk,
                "procedure_name": rec["procedure_name"],
                "category": cat,
                "hospital_id": rec_hid,
                "provider_name": rec.get("provider_name"),
                "use_scope": scope,
                "qty": qty,
                "unit": rec["unit"],
                "room_category": rec.get("room_category"),
                "price_kind": kind,
                "unit_min": mn,
                "unit_max": mx,
                "unit_display": format_interval(mn, mx) if mn is not None else "Price unknown",
                "line_min": line_min,
                "line_max": line_max,
                "line_display": format_interval(line_min, line_max) if line_min is not None else "Price unknown",
                "scope_note": rec.get("scope_note"),
                "billing_question": q,
                "evidence": _evidence_meta(rec),
            }
        )

    # Deduplicate warnings
    unique_warnings: list[dict[str, str]] = []
    seen_w: set[str] = set()
    for w in warnings:
        if w["en"] not in seen_w:
            seen_w.add(w["en"])
            unique_warnings.append(w)

    if excluded_lines:
        is_partial = is_partial or any(
            e["reason_code"] not in {"reference_only"} for e in excluded_lines
        )

    subtotal_obj = None
    if has_priced_item:
        subtotal_obj = {
            "min": subtotal_min,
            "max": subtotal_max,
            "is_fixed": subtotal_min == subtotal_max,
            "display": format_interval(subtotal_min, subtotal_max),
            "currency": "INR",
            "basis_note": (
                "Published single-publisher city range (not a binding quote, no midpoint implied)."
                if active_scenario == "city_scenario"
                else "Provider published tariffs / named clinician listings (confirm directly before payment)."
            ),
        }

    return {
        "location": location,
        "scenario_type": active_scenario,
        "hospital_id": active_provider_id,
        "items": items,
        "excluded_lines": excluded_lines,
        "reference_items": reference_items,
        "listing_items": listing_items,
        "unresolved_items": unresolved_items,
        "subtotal": subtotal_obj,
        "is_partial": is_partial,
        "has_blocks": len(excluded_lines) > 0,
        "warnings": unique_warnings,
        "questions_to_ask": questions,
        "unknown_extras_prompt": [
            {"en": "Medicines & consumables (ask if separate)", "hi": "दवाइयाँ और अन्य सामग्री (पूछें)"},
            {"en": "Additional diagnostics or repeat tests", "hi": "अतिरिक्त जाँच"},
            {"en": "Transport & attendant stay", "hi": "यात्रा और अटेंडेंट खर्च"},
            {"en": "Follow-up visits & extra bed days", "hi": "फॉलो-अप और अतिरिक्त बेड दिन"},
        ],
        "disclaimer": (
            "Government reference schedules are never deducted from patient budgets. "
            "Confirm current prices and scope directly with the provider."
        ),
    }
