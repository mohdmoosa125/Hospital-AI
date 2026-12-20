"""Coordinate safe navigation with the existing hybrid guide and price catalog."""
import re

from app.bhopal_directory import lookup
from app.retrieval import normalize_text, resolve_district



def navigate(req, result, repo):
    result["mode"] = "deterministic_demo"
    if result.get("action") in {"block_pii", "emergency", "urgent_clinical_advice", "refuse_clinical"}:
        return result
    text = normalize_text(req.query)
    knee = re.search(r"\bknee\b|घुटन|ghutn", text)
    district = resolve_district(text)
    public = lookup(req, result, district)
    if public:
        return public
    facilities = repo.get_facilities()
    price_question = re.search(r"price|cost|fee|charge|kitn|kharch|दाम|शुल्क|खर्च|कीमत|कितन", text)
    if price_question and not knee:
        named = [f for f in facilities if (f.get("locality") and f["locality"].lower() in text) or f["hospital_name"].removeprefix("Demo ").split(" [")[0].lower() in text]
        selected = [f for f in facilities if len(req.previous_hospitals) == 1 and f["hospital_id"] in req.previous_hospitals]
        targets = [f for f in (named or selected) if not district or f["district"] == district]
        if len(targets) == 1:
            service = result.get("resolved_service") or req.previous_service or "OPD"
            for pattern, key in [(r"cbc|सीबीसी", "CBC"), (r"mri|एमआरआई", "MRI"),
                                 (r"follow.?up", "FOLLOW_UP"), (r"opd|consultation|ओपीडी", "OPD")]:
                if re.search(pattern, text):
                    service = key
                    break
            return hospital_reply(dict(action="navigate", target_tab="hospitals", mode="deterministic_demo",
                                       resolved_district=targets[0]["district"]), targets, repo, req, service)
        if len(req.previous_hospitals) > 1 and re.search(r"this hospital|इस अस्पताल|is hospital", text):
            return dict(action="clarify", approved_text="अस्पताल चुनें।" if req.locale == "hi" else "Which hospital? Select its name or tell me its locality.",
                        mode="deterministic_demo")
    ids = [card.get("hospital_id") for card in result.get("evidence_cards", []) if card.get("type") == "facility"]
    if ids and not knee and not (req.previous_specialty == "Orthopaedics" and district and len(text.split()) <= 2) and result.get("target_tab") == "hospitals":
        providers = [f for hid in ids for f in facilities if f["hospital_id"] == hid]
        if providers:
            return hospital_reply(result, providers, repo, req)
    if not knee and not (req.previous_specialty == "Orthopaedics" and district and len(text.split()) <= 2):
        return result
    hi = req.locale == "hi"
    response = dict(action="clarify", intent="specialty_navigation", locale=req.locale,
                    resolved_specialty="Orthopaedics", resolved_district=district,
                    mode="deterministic_demo", evidence_cards=[], alternatives=[])
    response["context"] = dict(intent="specialty_navigation", specialty="Orthopaedics",
                               district=district, hospitals=[], service=None, budget_cap_inr=None)
    if not district:
        response["approved_text"] = "किस जिले में हड्डी और जोड़ विशेषज्ञ खोजें?" if hi else "Which district should I search for an orthopaedic specialist?"
        return response
    providers = [f for f in repo.get_facilities() if f["district"] == district
                 and "Orthopaedics" in (f.get("specialties") or [])]
    if not providers:
        response["approved_text"] = (f"{district} में हड्डी विशेषज्ञ की सूची उपलब्ध नहीं है।" if hi else
                                     f"No orthopaedics listing in our catalog for {district}.")
        return response
    response.update(action="navigate", target_tab="hospitals", mode="deterministic_demo")
    return hospital_reply(response, providers[:3], repo, req)


def hospital_reply(response, providers, repo, req, service="OPD"):
    hi = req.locale == "hi"
    prices = repo.get_prices()
    cards = []
    for facility in providers:
        hid = facility["hospital_id"]
        name = facility["hospital_name"].removesuffix(" [SYNTHETIC]")
        fees = []
        for row in prices:
            if (row.get("hospital_id") != hid or row.get("district") != facility["district"]
                    or row.get("use_scope") != "provider_scenario"):
                continue
            low = row.get("minimum_cost")
            high = row.get("maximum_cost")
            typical = row.get("typical_cost")
            if low is not None and high is not None:
                price = f"₹{low}–₹{high}" if low != high else f"₹{low}"
            elif typical is not None:
                price = f"₹{typical}"
            else:
                continue
            fees.append(dict(service=row["service_key"], price=price))
        matches = [fee["price"] for fee in fees if fee["service"] == service]
        display = ", ".join(dict.fromkeys(matches)) or ("शुल्क उपलब्ध नहीं" if hi else "Price unavailable")
        cards.append(dict(id=hid, name=name, address=(facility.get("address") or "").removesuffix(" [SYNTHETIC]"),
                          specialties=facility.get("specialties") or [], fees=fees,
                          price=f"{service} · {display}"))
    ids = [card["id"] for card in cards]
    context = dict(response.get("context") or {})
    context.update(hospitals=ids[:5], district=providers[0]["district"], service=service)
    response.update(hospital_cards=cards, evidence_cards=[], resolved_hospitals=ids,
                    context=context, approved_text="\n".join(f"{c['name']}, {c['price']}" for c in cards))
    return response
