"""Coordinate safe navigation with the existing hybrid guide and price catalog."""
import re

from app.retrieval import normalize_text, resolve_district
from app.services.llm.openrouter_client import choose


def navigate(req, result, repo):
    result["mode"] = "deterministic_demo"
    if result.get("action") in {"block_pii", "emergency", "urgent_clinical_advice", "refuse_clinical"}:
        return result
    text = normalize_text(req.query)
    knee = re.search(r"\bknee\b|घुटन|ghutn", text)
    district = resolve_district(text)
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
    options = (["घुटने के लिए हड्डी और जोड़ विशेषज्ञ से मूल्यांकन कराएँ।", "घुटने की जाँच के लिए अस्थि रोग विशेषज्ञ से मिल सकते हैं।"]
               if hi else ["An orthopaedic specialist can assess knee concerns.",
                           "Orthopaedics covers joints, including knees. Ask a clinician for an assessment."])
    intro, mode = choose("joint_navigation", options)
    question = "कौन सा इलाका या बजट पसंद है?" if hi else "Which locality or budget works for you?"
    lines = [intro, question]
    prices = repo.get_prices()
    for f in providers[:3]:
        line = f["hospital_name"]
        for p in prices:
            if (p.get("hospital_id") == f["hospital_id"] and p["district"] == district
                    and p["service_key"] == "OPD" and p["use_scope"] == "provider_scenario"
                    and p["verification_status"] == "synthetic_demo" and p.get("typical_cost") is not None):
                line += f" · {'सामान्य OPD उदाहरण' if hi else 'Indicative general OPD only'} ₹{p['typical_cost']} ({p['checked_on']})"
                break
        lines.append(line)
    response["context"]["hospitals"] = [f["hospital_id"] for f in providers[:3]]
    return dict(response, action="navigate", target_tab="hospitals", mode=mode,
                approved_text="\n".join(lines), resolved_hospitals=[f["hospital_id"] for f in providers[:3]])
