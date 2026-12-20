"""Rule-based government health scheme matcher (informational only).

Evaluates real scheme metadata from HEALTH_SCHEMES.json plus user-provided
age, state/residence, household category, care need, and existing cover.

Safety invariants:
- Never guarantees eligibility or benefit approval.
- Never deducts unverified scheme amounts from hospital bills or budgets.
- Missing inputs produce 'verify_officially' instead of guessed eligibility.
- Never accepts or stores Aadhaar, ABHA, phone numbers, or bank details.
"""

from __future__ import annotations

from typing import Any

# Bilingual step-by-step official application guidance per scheme ID / family
SCHEME_GUIDANCE: dict[str, dict[str, Any]] = {
    "PMJAY": {
        "scope_type": "national",
        "steps_en": [
            "Check family eligibility online at beneficiary.nha.gov.in or call 14555 (no Aadhaar/ABHA needed on Aarogyam).",
            "Confirm the chosen hospital is actively empanelled under PM-JAY for the specific procedure before admission.",
            "Visit the Ayushman Mitra desk inside the empanelled hospital with required ID documents for official e-KYC and pre-authorization.",
        ],
        "steps_hi": [
            "beneficiary.nha.gov.in पर या 14555 पर कॉल करके परिवार की पात्रता की आधिकारिक जांच करें (आरोग्यम पर आधार/ABHA दर्ज न करें)।",
            "भर्ती से पहले पुष्टि करें कि चुना गया अस्पताल उसी विशेष प्रक्रिया के लिए PM-JAY में सूचीबद्ध (empanelled) है।",
            "आधिकारिक e-KYC और पूर्व-स्वीकृति के लिए आवश्यक पहचान पत्रों के साथ अस्पताल के आयुष्मान मित्र डेस्क से संपर्क करें।",
        ],
        "docs_note_en": "Bring government photo ID and family ration/eligibility card directly to the official hospital desk.",
        "docs_note_hi": "सरकारी फोटो पहचान पत्र और परिवार राशन/पात्रता कार्ड सीधे अस्पताल के आधिकारिक डेस्क पर ले जाएं।",
    },
    "MP_NIRAMAYAM": {
        "scope_type": "mp",
        "steps_en": [
            "Verify Madhya Pradesh family eligibility (SECC / NFSA / Sambal / state-specified categories) at ayushmanbharat.mp.gov.in or 1800-233-2085.",
            "Confirm hospital empanelment status and package availability under Ayushman Bharat Niramayam MP.",
            "Complete cashless pre-authorization through the hospital Ayushman Mitra desk before planned admission.",
        ],
        "steps_hi": [
            "ayushmanbharat.mp.gov.in पर या 1800-233-2085 पर मध्य प्रदेश परिवार पात्रता (SECC / NFSA / संबल / राज्य श्रेणियाँ) जांचें।",
            "आयुष्मान भारत निरामयम म.प्र. के अंतर्गत अस्पताल की सूचीबद्धता और पैकेज उपलब्धता की पुष्टि करें।",
            "नियोजित भर्ती से पहले अस्पताल के आयुष्मान मित्र डेस्क के माध्यम से कैशलेस पूर्व-स्वीकृति पूरी करें।",
        ],
        "docs_note_en": "Carry Samagra/ration card and valid photo ID directly to the authorized desk (never upload here).",
        "docs_note_hi": "समग्र/राशन कार्ड और वैध फोटो पहचान पत्र सीधे अधिकृत डेस्क पर ले जाएं (यहाँ अपलोड न करें)।",
    },
    "PMJAY_70": {
        "scope_type": "national",
        "steps_en": [
            "Senior citizens aged 70+ can verify Ayushman Vay Vandana enrolment at beneficiary.nha.gov.in or the Ayushman App.",
            "Check whether existing family/government cover rules require choosing one route before registering.",
            "Confirm procedure empanelment and pre-authorization requirements with the hospital Ayushman Mitra desk.",
        ],
        "steps_hi": [
            "70+ वर्ष के वरिष्ठ नागरिक beneficiary.nha.gov.in या आयुष्मान ऐप पर आयुष्मान वय वंदना नामांकन की जांच कर सकते हैं।",
            "पंजीकरण से पहले जांच लें कि मौजूदा परिवार/सरकारी योजना के नियमों के तहत एक मार्ग चुनना आवश्यक है या नहीं।",
            "अस्पताल के आयुष्मान मित्र डेस्क से पैकेज उपलब्धता और पूर्व-स्वीकृति की पुष्टि करें।",
        ],
        "docs_note_en": "Age proof (70+) is verified directly on official NHA portals — never enter ID numbers here.",
        "docs_note_hi": "आयु प्रमाण (70+) की जांच सीधे आधिकारिक NHA पोर्टल पर होती है — यहाँ आईडी नंबर दर्ज न करें।",
    },
    "JSSK": {
        "scope_type": "national",
        "steps_en": [
            "Contact the nearest public/government health facility, PHC, CHC, or District Hospital maternity wing.",
            "Register pregnancy/ANC early with the local ASHA worker or ANM to coordinate referral and transport support.",
            "Ask the facility desk which entitlements (delivery, drugs, diagnostics, transport, sick-infant care) are currently available on site.",
        ],
        "steps_hi": [
            "निकटतम सरकारी स्वास्थ्य केंद्र (PHC, CHC) या जिला अस्पताल के प्रसूति विभाग से संपर्क करें।",
            "रेफरल और परिवहन सहायता के लिए स्थानीय आशा कार्यकर्ता या ANM के साथ प्रसवपूर्व (ANC) पंजीकरण कराएं।",
            "अस्पताल डेस्क से पूछें कि वर्तमान में कौन सी सुविधाएं (प्रसव, दवाएं, जाँच, परिवहन, नवजात देखभाल) उपलब्ध हैं।",
        ],
        "docs_note_en": "Applies at public health facilities; verify private-facility exclusions directly.",
        "docs_note_hi": "यह सरकारी स्वास्थ्य संस्थानों पर लागू होता है; निजी अस्पताल अपवादों की पुष्टि सीधे करें।",
    },
    "MP_RBSK": {
        "scope_type": "mp",
        "steps_en": [
            "Ask your local Anganwadi centre, government school, or ASHA worker about RBSK mobile health team screening schedules.",
            "Children screened and referred are routed through the District Early Intervention Centre (DEIC) at the District Hospital.",
            "Confirm referral documents and partner hospital availability directly with the DEIC coordinator.",
        ],
        "steps_hi": [
            "स्थानीय आंगनवाड़ी केंद्र, सरकारी स्कूल या आशा कार्यकर्ता से RBSK मोबाइल स्वास्थ्य टीम की स्क्रीनिंग तिथि पूछें।",
            "स्क्रीनिंग के बाद रेफर किए गए बच्चों को जिला अस्पताल के DEIC (जिला शीघ्र हस्तक्षेप केंद्र) के माध्यम से भेजा जाता है।",
            "रेफरल दस्तावेज और अस्पताल उपलब्धता की पुष्टि सीधे DEIC समन्वयक से करें।",
        ],
        "docs_note_en": "Screening and referral programme for children up to 18 years in Madhya Pradesh.",
        "docs_note_hi": "मध्य प्रदेश में 18 वर्ष तक के बच्चों के लिए स्क्रीनिंग और रेफरल कार्यक्रम।",
    },
}

DEFAULT_GUIDANCE: dict[str, Any] = {
    "scope_type": "national",
    "steps_en": [
        "Verify current eligibility rules directly on the scheme's official government portal or helpline 14555.",
        "Confirm active hospital empanelment before admission or payment.",
    ],
    "steps_hi": [
        "योजना के आधिकारिक सरकारी पोर्टल या हेल्पलाइन 14555 पर वर्तमान पात्रता नियमों की सीधे पुष्टि करें।",
        "भर्ती या भुगतान से पहले अस्पताल की सक्रिय सूचीबद्धता की पुष्टि करें।",
    ],
    "docs_note_en": "Never share Aadhaar, ABHA, or financial IDs with unofficial apps.",
    "docs_note_hi": "गैर-आधिकारिक ऐप पर आधार, ABHA या वित्तीय आईडी साझा न करें।",
}

HOUSEHOLD_LABELS = {
    "unknown": ("Not specified", "उल्लेख नहीं"),
    "secc_bpl_aay": ("BPL / Antyodaya (AAY) / SECC listed", "बीपीएल / अंत्योदय (AAY) / SECC सूचीबद्ध"),
    "nf_sambal_ews": ("NFSA ration card / Sambal / State priority", "NFSA राशन कार्ड / संबल / राज्य प्राथमिकता"),
    "general_apl": ("General / APL household", "सामान्य / APL परिवार"),
    "govt_employee": ("Government employee / pensioner (CGHS/other)", "सरकारी कर्मचारी / पेंशनभोगी (CGHS/अन्य)"),
}


def _eval_rule(
    rule: list[Any],
    *,
    state: str,
    age_years: int | None,
    care_need: str,
) -> tuple[str, str, str]:
    """Return ('pass' | 'fail' | 'missing', msg_en, msg_hi) for a HEALTH_SCHEMES discover_all rule."""
    if len(rule) != 3:
        return "missing", "Check eligibility officially.", "पात्रता की आधिकारिक जांच करें।"
    field, op, expected = rule

    if field == "state":
        if not state:
            return "missing", f"State required ({expected}).", f"राज्य की जानकारी आवश्यक ({expected})।"
        if op == "eq" and state.upper() == str(expected).upper():
            return "pass", f"Residence matches {expected}.", f"निवास {expected} से मेल खाता है।"
        return "fail", f"State route applies to {expected} residents only.", f"यह राज्य मार्ग केवल {expected} निवासियों के लिए है।"

    if field == "age_years":
        if age_years is None:
            return "missing", f"Age not entered (rule: {op} {expected} yrs).", f"आयु दर्ज नहीं की गई (नियम: {op} {expected} वर्ष)।"
        if op == "gte":
            return (
                ("pass", f"Age {age_years} meets {expected}+ criterion.", f"आयु {age_years} वर्ष {expected}+ शर्त पूरी करती है।")
                if age_years >= expected
                else ("fail", f"Requires age {expected}+ years.", f"इसके लिए आयु {expected}+ वर्ष होनी चाहिए।")
            )
        if op == "lte":
            return (
                ("pass", f"Age {age_years} is within ≤{expected} yrs.", f"आयु {age_years} वर्ष ≤{expected} सीमा में है।")
                if age_years <= expected
                else ("fail", f"Applies to ages ≤{expected} years.", f"यह ≤{expected} वर्ष की आयु पर लागू है।")
            )

    if field == "care":
        if not care_need:
            return "missing", "Care need not specified — verify relevance officially.", "देखभाल की आवश्यकता दर्ज नहीं है — आधिकारिक पुष्टि करें।"
        if op == "in" and isinstance(expected, list):
            if care_need in expected:
                return "pass", f"Matches selected care need ({care_need}).", f"चयनित देखभाल आवश्यकता ({care_need}) से मेल खाता है।"
            return "fail", f"Targeted at {', '.join(expected)}.", f"यह {', '.join(expected)} के लिए है।"
        if op == "eq":
            if care_need == expected:
                return "pass", f"Matches selected care need ({care_need}).", f"चयनित देखभाल आवश्यकता ({care_need}) से मेल खाता है।"
            return "fail", f"Targeted at '{expected}'.", f"यह '{expected}' के लिए है।"

    return "missing", "Verify criterion officially.", "इस शर्त की आधिकारिक पुष्टि करें।"


def match_schemes(
    schemes: list[dict[str, Any]],
    *,
    state: str = "MP",
    age_years: int | None = None,
    household_category: str = "unknown",
    care_need: str = "",
    existing_cover: str = "none",
    region_filter: str = "all",
) -> dict[str, Any]:
    """Rule-based transparent scheme discovery. Never guarantees eligibility."""
    norm_state = (state or "MP").strip().upper()
    norm_hh = (household_category or "unknown").strip().lower()
    norm_care = (care_need or "").strip().lower()
    norm_cover = (existing_cover or "none").strip().lower()
    norm_region = (region_filter or "all").strip().lower()

    results: list[dict[str, Any]] = []

    for s in schemes:
        sid = s["scheme_id"]
        guidance = SCHEME_GUIDANCE.get(sid, DEFAULT_GUIDANCE)
        scope_type = guidance["scope_type"]

        if norm_region == "national" and scope_type != "national":
            continue
        if norm_region == "mp" and scope_type != "mp":
            continue

        matched_rules: list[dict[str, str]] = []
        missing_rules: list[dict[str, str]] = []
        unmet_rules: list[dict[str, str]] = []

        for rule in s.get("discover_all") or []:
            outcome, msg_en, msg_hi = _eval_rule(
                rule, state=norm_state, age_years=age_years, care_need=norm_care
            )
            entry = {"en": msg_en, "hi": msg_hi}
            if outcome == "pass":
                matched_rules.append(entry)
            elif outcome == "fail":
                unmet_rules.append(entry)
            else:
                missing_rules.append(entry)

        # Enrich with household_category and existing_cover hints (never auto-rejecting unless clear!)
        if sid in ("PMJAY", "MP_NIRAMAYAM"):
            if norm_hh in ("secc_bpl_aay", "nf_sambal_ews"):
                matched_rules.append({
                    "en": f"Household category ({HOUSEHOLD_LABELS[norm_hh][0]}) commonly aligns with official verification criteria.",
                    "hi": f"परिवार श्रेणी ({HOUSEHOLD_LABELS[norm_hh][1]}) अक्सर आधिकारिक सत्यापन श्रेणियों में आती है।",
                })
            elif norm_hh == "general_apl":
                missing_rules.append({
                    "en": "General/APL households usually need SECC/state priority verification or age 70+ route — confirm officially.",
                    "hi": "सामान्य/APL परिवारों को SECC/राज्य सूची या 70+ आयु मार्ग की आधिकारिक पुष्टि करनी होती है।",
                })
            elif norm_hh == "govt_employee":
                missing_rules.append({
                    "en": "Government employees/pensioners often hold separate CGHS/state rules — verify overlap rules officially.",
                    "hi": "सरकारी कर्मचारी/पेंशनभोगी के लिए अक्सर CGHS/अलग नियम लागू होते हैं — आधिकारिक जांच करें।",
                })
            else:
                missing_rules.append({
                    "en": "Household category not specified — check SECC/ration/Sambal status officially.",
                    "hi": "परिवार श्रेणी दर्ज नहीं की गई — SECC/राशन/संबल स्थिति की आधिकारिक जांच करें।",
                })

            if norm_cover == "pmjay_card":
                matched_rules.append({
                    "en": "You indicated an existing Ayushman/PM-JAY card — verify active status & empanelment at the hospital desk.",
                    "hi": "आपने पहले से आयुष्मान/PM-JAY कार्ड बताया है — अस्पताल डेस्क पर सक्रिय स्थिति और सूचीबद्धता जांचें।",
                })
            elif norm_cover == "cghs":
                missing_rules.append({
                    "en": "With existing CGHS cover, check separate CGHS rate schedules (never auto-deducted here).",
                    "hi": "मौजूदा CGHS कवर होने पर अलग CGHS दर सूची देखें (यहाँ स्वचालित रूप से घटाया नहीं जाता)।",
                })
            elif norm_cover == "private":
                missing_rules.append({
                    "en": "Private insurance policy terms vary — ask insurer about cashless network & co-pay separately.",
                    "hi": "निजी बीमा की शर्तें अलग होती हैं — कैशलेस नेटवर्क और को-पे के बारे में बीमा कंपनी से पूछें।",
                })

        if sid == "PMJAY_70" and norm_cover in ("cghs", "private"):
            missing_rules.append({
                "en": "Official 70+ rules govern choosing between existing government schemes and Ayushman Vay Vandana — confirm before enrolment.",
                "hi": "मौजूदा सरकारी योजना और आयुष्मान वय वंदना के बीच चयन के लिए आधिकारिक 70+ नियम जांचें।",
            })

        # Determine transparent status
        if unmet_rules:
            if any("State route" in u["en"] for u in unmet_rules):
                match_status = "outside_scope"
            else:
                match_status = "unlikely_by_rule"
        elif missing_rules:
            match_status = "verify_officially" if not matched_rules else "possible_match"
        elif matched_rules:
            match_status = "possible_match"
        else:
            match_status = "verify_officially"

        # Sort priority: possible_match > verify_officially > unlikely_by_rule > outside_scope
        order = {"possible_match": 0, "verify_officially": 1, "unlikely_by_rule": 2, "outside_scope": 3}

        results.append({
            "scheme_id": sid,
            "family": s["family"],
            "scope_type": scope_type,
            "scheme_name": s["scheme_name"],
            "eligibility": s["eligibility"],
            "coverage": s["coverage"],
            "exclusions": s.get("exclusions") or [],
            "next_step": s["next_step"],
            "verification_url": s.get("verification_url"),
            "source_urls": s.get("source_urls") or [],
            "source_date": s.get("source_date"),
            "match_status": match_status,
            "sort_order": order[match_status],
            "matched_rules": matched_rules,
            "missing_info_rules": missing_rules,
            "unmet_rules": unmet_rules,
            "application_steps_en": guidance["steps_en"],
            "application_steps_hi": guidance["steps_hi"],
            "documents_note_en": guidance["docs_note_en"],
            "documents_note_hi": guidance["docs_note_hi"],
            "deducted_from_budget": False,
        })

    results.sort(key=lambda x: (x["sort_order"], 0 if x["scope_type"] == "national" else 1, x["scheme_name"]))
    for r in results:
        r.pop("sort_order", None)

    summary = {
        "possible_match": sum(1 for r in results if r["match_status"] == "possible_match"),
        "verify_officially": sum(1 for r in results if r["match_status"] == "verify_officially"),
        "unlikely_by_rule": sum(1 for r in results if r["match_status"] == "unlikely_by_rule"),
        "outside_scope": sum(1 for r in results if r["match_status"] == "outside_scope"),
    }

    return {
        "inputs": {
            "state": norm_state,
            "age_years": age_years,
            "household_category": norm_hh,
            "care_need": norm_care,
            "existing_cover": norm_cover,
            "region_filter": norm_region,
        },
        "summary": summary,
        "matches": results,
        "disclaimer_en": (
            "Rule-based screening only — never guarantees eligibility or benefits. "
            "Government scheme amounts are never automatically deducted from estimates. "
            "Confirm officially at beneficiary.nha.gov.in or helpline 14555."
        ),
        "disclaimer_hi": (
            "केवल नियम-आधारित जानकारी — यह पात्रता या लाभ की गारंटी नहीं है। "
            "सरकारी योजना की राशि अनुमानित खर्च से अपने आप नहीं घटाई जाती। "
            "beneficiary.nha.gov.in या हेल्पलाइन 14555 पर आधिकारिक पुष्टि करें।"
        ),
    }
