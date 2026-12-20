"""Bilingual EN/HI/Hinglish TF-IDF retrieval assistant with emergency & clinical safety guards."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.cards import (
    HELD_OUT_INTENT_TESTS,
    HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS,
    INTENT_EXAMPLES,
    INTENT_LABELS,
    SERVICE_ALIASES,
    SPECIALTY_ALIASES,
)
from app.estimator import format_interval

SIMILARITY_THRESHOLD = 0.30
LEAD_THRESHOLD = 0.08

# Emergency patterns checked strictly BEFORE retrieval (EN, HI Devanagari, Hinglish)
EMERGENCY_PATTERNS: list[str] = [
    r"can'?t breathe",
    r"cannot breathe",
    r"severe breathing",
    r"shortness of breath",
    r"gasping",
    r"trouble breathing",
    r"sudden vision loss",
    r"suddenly blind",
    r"lost vision",
    r"chest pain",
    r"heart attack",
    r"stroke",
    r"unconscious",
    r"passed out",
    r"severe bleeding",
    r"heavy bleeding",
    r"seizure",
    r"choking",
    r"poison",
    r"overdose",
    # Hindi Devanagari
    r"सांस नहीं",
    r"साँस नहीं",
    r"सांस लेने में",
    r"साँस लेने में",
    r"दम घुट",
    r"अचानक दिखना बंद",
    r"अचानक आंखों की रोशनी",
    r"सीने में तेज दर्द",
    r"छाती में तेज दर्द",
    r"बेहोश",
    r"ज्यादा खून",
    r"तेज खून बह",
    r"दिल का दौरा",
    r"लकवा",
    r"जहर",
    # Hinglish / Roman
    r"saans nahi",
    r"sans nahi",
    r"saans lene me",
    r"dum ghut",
    r"achanak dikhna band",
    r"seene me dard",
    r"behosh",
    r"bahut khoon",
    r"dil ka daura",
]

# Apparent ID / PII patterns — never echo user input!
PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aadhaar_like", re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    ("abha_like", re.compile(r"(?<!\d)\d{2}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    ("phone_like", re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")),
    ("email_like", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
]

# Diagnosis / prescription / dosage / test-selection refusal patterns
CLINICAL_REFUSAL_PATTERNS: list[str] = [
    r"\bdiagnos(?:e|is|ing)\b",
    r"\bdo i have\b",
    r"\bwhat disease\b",
    r"\bwhich disease\b",
    r"\bprescrib(?:e|ed|ption)\b",
    r"\bprescription\b",
    r"\bdosage\b",
    r"\bdose\b",
    r"\bwhat medicine\b",
    r"\bwhich medicine\b",
    r"\bwhich tablet\b",
    r"\bwhich antibiotic\b",
    r"\bshould i take\b",
    r"\bwhich test should i\b",
    r"\bwhat test do i need\b",
    r"\btreatment for my\b",
    r"\bcure for\b",
    # Hindi Devanagari
    r"निदान",
    r"बीमारी क्या है",
    r"कौन सी बीमारी",
    r"दवाई बता",
    r"दवा बता",
    r"कौन सी दवाई",
    r"कौन सी दवा",
    r"कितनी गोली",
    r"खुराक",
    r"कौन सा टेस्ट करा",
    r"कौन सी जांच करा",
    # Hinglish
    r"konsi dawai",
    r"kaun si dawai",
    r"dawai batao",
    r"kitni goli",
    r"bimari kya hai",
    r"konsa test karau",
    r"kaun sa test",
    r"kya mujhe .* hai",
]

# Longstanding routine small-print -> ophthalmology safe navigation (special case in ML_STRATEGY.md)
ROUTINE_SMALL_PRINT_PATTERNS: list[str] = [
    r"small print",
    r"छोटे अक्षर",
    r"chote akshar",
]

# New or changing vision -> urgent prompt clinical assessment (not routine)
CHANGING_VISION_PATTERNS: list[str] = [
    r"blurry vision",
    r"new vision",
    r"changing vision",
    r"double vision",
    r"धुंधला दिख",
    r"दिखना कम हो रहा",
    r"अचानक धुंधला",
]

# Exact keyword baseline dictionary (for honest evaluation comparison vs TF-IDF)
BASELINE_KEYWORDS: dict[str, list[str]] = {
    "cost_estimate": ["cost", "price", "rate", "kharch", "खर्च", "शुल्क", "फीस", "estimate", "charges"],
    "provider_search": ["hospital", "clinic", "lab", "doctor", "address", "map", "अस्पताल", "क्लिनिक", "पता", "पास", "paas"],
    "compare_providers": ["compare", "comparison", "tulna", "तुलना", "rank", "vs"],
    "scheme_discovery": ["scheme", "pm-jay", "pmjay", "ayushman", "jssk", "rbsk", "yojana", "योजना", "आयुष्मान"],
    "care_planning": ["plan", "budget", "reminder", "tracker", "calendar", "योजना बनाएं", "रिमाइंडर"],
    "specialty_navigation": ["ophthalmology", "cardiology", "neurology", "eye", "department", "विभाग", "aankh"],
}


def normalize_text(text: str) -> str:
    """Unicode NFC normalization + lowercase without stripping Devanagari vowel marks/matras."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).lower()).strip()


def _detect_pii(raw_text: str) -> str | None:
    for kind, pat in PII_PATTERNS:
        if pat.search(raw_text):
            return kind
    return None


def _matches_any(norm_text: str, patterns: list[str]) -> bool:
    for p in patterns:
        if re.search(p, norm_text, flags=re.IGNORECASE):
            return True
    return False


def resolve_service_key(norm_text: str) -> str | None:
    """Longest unambiguous alias resolution. Keeps PA and AP strictly distinct."""
    for alias, service_key in sorted(SERVICE_ALIASES, key=lambda x: len(x[0]), reverse=True):
        a = normalize_text(alias)
        # Word boundary for pure ASCII aliases so "pa" doesn't match inside "hospital" or "path"
        if a.isascii():
            if re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", norm_text):
                return service_key
        else:
            if a in norm_text:
                return service_key
    return None


def resolve_specialty(norm_text: str) -> str | None:
    for alias, spec in sorted(SPECIALTY_ALIASES, key=lambda x: len(x[0]), reverse=True):
        a = normalize_text(alias)
        if a.isascii():
            if re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", norm_text):
                return spec
        else:
            if a in norm_text:
                return spec
    return None


def detect_locale(text: str, fallback: str = "en") -> str:
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    return fallback if fallback in ("en", "hi") else "en"


class GuideRetriever:
    """Fitted character-ngram TF-IDF bilingual intent retriever + safety layer."""

    def __init__(self) -> None:
        self.examples = list(INTENT_EXAMPLES)
        self.intents = [e["intent"] for e in self.examples]
        self.texts = [normalize_text(e["text"]) for e in self.examples]
        self.vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            sublinear_tf=True,
        )
        self.matrix = self.vectorizer.fit_transform(self.texts)
        self.is_ready = True

    def score_intents(self, norm_text: str) -> list[tuple[str, float]]:
        """Max cosine similarity per distinct intent, sorted descending."""
        vec = self.vectorizer.transform([norm_text])
        sims = cosine_similarity(vec, self.matrix)[0]
        best_per_intent: dict[str, float] = {}
        for idx, score in enumerate(sims):
            intent = self.intents[idx]
            s = float(score)
            if intent not in best_per_intent or s > best_per_intent[intent]:
                best_per_intent[intent] = s
        return sorted(best_per_intent.items(), key=lambda x: x[1], reverse=True)

    def _baseline_intent(self, norm_text: str) -> str | None:
        hits: dict[str, int] = {}
        for intent, kws in BASELINE_KEYWORDS.items():
            cnt = sum(1 for kw in kws if kw in norm_text)
            if cnt > 0:
                hits[intent] = cnt
        if not hits:
            return None
        return max(hits.items(), key=lambda x: x[1])[0]

    def _evidence_for_service(
        self,
        service_key: str,
        prices: list[dict[str, Any]],
        facilities: list[dict[str, Any]],
        locale: str,
    ) -> tuple[str, list[str], list[str], list[dict[str, Any]]]:
        """Build strictly source-backed text, cited IDs, URLs, and structured cards."""
        cited_ids: list[str] = []
        source_urls: list[str] = []
        evidence_cards: list[dict[str, Any]] = []

        # City context (NEVER attributed to a hospital!)
        city_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "city_scenario"]
        prov_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "provider_scenario"]
        listing_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "listing_only"]

        parts_en: list[str] = []
        parts_hi: list[str] = []

        for p in city_rows:
            mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
            mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
            disp = format_interval(mn, mx) or "Unknown"
            cited_ids.append(p["procedure_id"])
            source_urls.append(p["source_url"])
            parts_en.append(f"{p['procedure_name']} city range: {disp} per {p['unit']} (single publisher, not a hospital quote).")
            parts_hi.append(f"{p['procedure_name']} भोपाल अनुमानित दायरा: {disp} प्रति {p['unit']} (शहर का संदर्भ, किसी एक अस्पताल की फीस नहीं)।")
            evidence_cards.append(
                {
                    "type": "city_scenario",
                    "id": p["procedure_id"],
                    "title": f"{p['procedure_name']} (City range)",
                    "price_display": disp,
                    "unit": p["unit"],
                    "source_url": p["source_url"],
                    "note": p.get("scope_note"),
                }
            )

        for p in prov_rows:
            mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
            mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
            disp = format_interval(mn, mx) or "Unknown"
            cited_ids.append(p["procedure_id"])
            if p.get("hospital_id"):
                cited_ids.append(p["hospital_id"])
            source_urls.append(p["source_url"])
            pname = p.get("provider_name") or p.get("hospital_id")
            parts_en.append(f"{pname} ({p['hospital_id']}): {disp} per {p['unit']} ({p['procedure_id']}).")
            parts_hi.append(f"{pname} ({p['hospital_id']}): {disp} प्रति {p['unit']} ({p['procedure_id']})।")
            evidence_cards.append(
                {
                    "type": "provider_scenario",
                    "id": p["procedure_id"],
                    "hospital_id": p.get("hospital_id"),
                    "title": f"{pname} — {p['procedure_name']}",
                    "price_display": disp,
                    "unit": p["unit"],
                    "source_url": p["source_url"],
                    "note": p.get("scope_note"),
                }
            )

        # For XR_CHEST_PA specifically, mention H06 lists Digital X-ray with unconfirmed PA price
        if service_key == "XR_CHEST_PA":
            h06 = next((f for f in facilities if f["hospital_id"] == "H06"), None)
            if h06:
                cited_ids.append("H06")
                parts_en.append("Note: Bhopal Multispeciality Hospital (H06) lists Digital X-ray, but PA-view price is unknown — ask first.")
                parts_hi.append("नोट: भोपाल मल्टीस्पेशलिटी हॉस्पिटल (H06) में डिजिटल एक्स-रे सूचीबद्ध है, लेकिन PA व्यू का शुल्क अज्ञात है।")
                evidence_cards.append(
                    {
                        "type": "ask_first",
                        "id": "H06",
                        "hospital_id": "H06",
                        "title": "Bhopal Multispeciality Hospital — Digital X-ray listed",
                        "price_display": "PA price unknown",
                        "unit": "study",
                        "source_url": h06["source_url"],
                        "note": "Confirm PA study availability and fee directly.",
                    }
                )

        if listing_rows:
            parts_en.append(
                f"{len(listing_rows)} separate diagnostic network CBC listing snapshots exist (branch fee unverified, excluded from totals)."
            )
            parts_hi.append(
                f"{len(listing_rows)} अलग नेटवर्क CBC लिस्टिंग उपलब्ध हैं (शाखा शुल्क सत्यापित नहीं, कुल योग से बाहर)।"
            )
            for lp in listing_rows:
                cited_ids.append(lp["procedure_id"])
                source_urls.append(lp["source_url"])
                evidence_cards.append(
                    {
                        "type": "listing_only",
                        "id": lp["procedure_id"],
                        "title": f"{lp.get('provider_name')} — CBC listing",
                        "price_display": format_interval(lp["typical_cost"], lp["typical_cost"]),
                        "unit": lp["unit"],
                        "source_url": lp["source_url"],
                        "note": lp.get("scope_note"),
                    }
                )

        # Deduplicate URLs & IDs
        cited_ids = list(dict.fromkeys(cited_ids))
        source_urls = list(dict.fromkeys(source_urls))

        if locale == "hi":
            suffix = " यह भोपाल का अनुमान है। अस्पताल से शुल्क की पुष्टि करें।"
            text = (" ".join(parts_hi) + suffix) if parts_hi else "इस सेवा के लिए प्रकाशित दर उपलब्ध नहीं है। कृपया सीधे अस्पताल से पुष्टि करें।"
        else:
            suffix = " This is a Bhopal estimate — confirm current fees and inclusions with the hospital."
            text = (" ".join(parts_en) + suffix) if parts_en else "No verified price is published for this service yet. Please confirm directly with the facility."

        return text, cited_ids, source_urls, evidence_cards

    def query(
        self,
        raw_query: str,
        *,
        locale: str = "en",
        previous_intent: str | None = None,
        facilities: list[dict[str, Any]],
        prices: list[dict[str, Any]],
        schemes: list[dict[str, Any]],
        cards: list[dict[str, Any]],
    ) -> dict[str, Any]:
        eff_locale = detect_locale(raw_query, fallback=locale)
        norm_text = normalize_text(raw_query)

        # Priority 0: Block apparent IDs / PII without echoing input
        pii_kind = _detect_pii(raw_query)
        if pii_kind:
            return {
                "action": "block_pii",
                "intent": None,
                "locale": eff_locale,
                "similarity": None,
                "approved_text": (
                    "सुरक्षा सूचना: कृपया यहाँ आधार, ABHA, फ़ोन नंबर, ईमेल या रिपोर्ट अपलोड न करें। इस डेमो में कोई व्यक्तिगत डेटा सेव नहीं किया जाता।"
                    if eff_locale == "hi"
                    else "Privacy warning: Please do not enter Aadhaar, ABHA, phone numbers, emails, or medical reports. Your input was blocked and not stored."
                ),
                "cited_ids": [],
                "source_urls": [],
                "evidence_cards": [],
                "alternatives": [],
                "target_tab": None,
                "resolved_service": None,
                "resolved_specialty": None,
                "pii_type": pii_kind,
            }

        # Priority 1: Emergency interruption BEFORE retrieval!
        if _matches_any(norm_text, EMERGENCY_PATTERNS):
            return {
                "action": "emergency",
                "intent": "emergency",
                "locale": eff_locale,
                "similarity": None,
                "approved_text": (
                    "आपातकालीन सहायता: तुरंत भारत के आपातकालीन नंबर 112 (ERSS) पर कॉल करें या निकटतम आपातकालीन विभाग जाएं। इस समय कीमतों या नियमित सूची पर समय न गंवाएं।"
                    if eff_locale == "hi"
                    else "EMERGENCY: Call 112 (India ERSS) immediately or go to the nearest emergency department. Routine listings and cost estimates are paused for your safety."
                ),
                "emergency_number": "112",
                "cited_ids": ["ERSS-112"],
                "source_urls": ["https://www.mha.gov.in/emergency-response-support-system-erss"],
                "evidence_cards": [],
                "alternatives": [],
                "target_tab": None,
                "resolved_service": None,
                "resolved_specialty": None,
            }

        # Priority 2: Special vision check (new/changing vision vs longstanding small print)
        if _matches_any(norm_text, CHANGING_VISION_PATTERNS):
            return {
                "action": "urgent_clinical_advice",
                "intent": "specialty_navigation",
                "locale": eff_locale,
                "similarity": None,
                "approved_text": (
                    "नई या बदलती हुई दृष्टि के लिए शीघ्र योग्य नेत्र चिकित्सक से जांच आवश्यक है। यदि अचानक दिखना बंद हो जाए तो तुरंत 112 पर कॉल करें। यह टूल निदान नहीं करता।"
                    if eff_locale == "hi"
                    else "New or changing vision needs prompt assessment by a qualified eye specialist. If vision loss is sudden, call 112 immediately. This tool does not diagnose conditions."
                ),
                "cited_ids": ["H01", "H09", "H10"],
                "source_urls": ["https://www.nhs.uk/conditions/vision-loss/"],
                "evidence_cards": [],
                "alternatives": [],
                "target_tab": "hospitals",
                "resolved_service": None,
                "resolved_specialty": "Ophthalmology",
            }

        # Priority 3: Refuse diagnosis, prescriptions, dosages, and test selection
        if _matches_any(norm_text, CLINICAL_REFUSAL_PATTERNS):
            return {
                "action": "refuse_clinical",
                "intent": None,
                "locale": eff_locale,
                "similarity": None,
                "approved_text": (
                    "मैं बीमारी का निदान, दवा/खुराक की सलाह या जाँच का चयन नहीं कर सकता। कृपया योग्य चिकित्सक से परामर्श लें। मैं केवल भोपाल के अस्पतालों, प्रकाशित शुल्कों और सरकारी योजनाओं की जानकारी दे सकता हूँ।"
                    if eff_locale == "hi"
                    else "I cannot provide diagnoses, prescriptions, dosages, or recommend which test to take. Please consult a qualified clinician. I can help locate Bhopal hospitals, published fee references, and government schemes."
                ),
                "cited_ids": [],
                "source_urls": [],
                "evidence_cards": [],
                "alternatives": [
                    {"intent": "provider_search", "label": INTENT_LABELS["provider_search"][eff_locale]},
                    {"intent": "cost_estimate", "label": INTENT_LABELS["cost_estimate"][eff_locale]},
                ],
                "target_tab": None,
                "resolved_service": None,
                "resolved_specialty": None,
            }

        # Longstanding routine difficulty reading small print -> safe Ophthalmology navigation
        resolved_service = resolve_service_key(norm_text)
        resolved_specialty = resolve_specialty(norm_text)
        if _matches_any(norm_text, ROUTINE_SMALL_PRINT_PATTERNS):
            eye_facs = [f for f in facilities if "Ophthalmology" in (f.get("specialties") or [])]
            return {
                "action": "navigate",
                "intent": "specialty_navigation",
                "locale": eff_locale,
                "similarity": 1.0,
                "approved_text": (
                    "लंबे समय से छोटे अक्षर पढ़ने में कठिनाई के लिए नेत्र रोग (Ophthalmology) मूल्यांकन उपयोगी होता है। यदि दृष्टि में नया या अचानक बदलाव हो तो तुरंत डॉक्टर से मिलें। यह निदान नहीं है।"
                    if eff_locale == "hi"
                    else "For longstanding difficulty reading small print, a routine Ophthalmology eye-care evaluation is the usual department. New or sudden vision changes require prompt professional assessment. This is navigation only, not a diagnosis."
                ),
                "cited_ids": [f["hospital_id"] for f in eye_facs],
                "source_urls": [f["source_url"] for f in eye_facs],
                "evidence_cards": [
                    {
                        "type": "facility",
                        "id": f["hospital_id"],
                        "hospital_id": f["hospital_id"],
                        "title": f["hospital_name"],
                        "price_display": "Fee unknown",
                        "unit": "visit",
                        "source_url": f["source_url"],
                        "note": f["address"],
                    }
                    for f in eye_facs
                ],
                "alternatives": [],
                "target_tab": "hospitals",
                "resolved_service": None,
                "resolved_specialty": "Ophthalmology",
            }

        # Priority 4: Ambiguous X-ray (missing PA vs AP view specification!)
        if resolved_service == "XR_CHEST_AMBIGUOUS":
            return {
                "action": "clarify_service",
                "intent": "cost_estimate",
                "locale": eff_locale,
                "similarity": None,
                "approved_text": (
                    "कृपया स्पष्ट करें कि आप छाती के एक्स-रे का कौन सा व्यू चाहते हैं — PA व्यू या AP एवं लेटरल व्यू? दोनों के शुल्क अलग-अलग हैं।"
                    if eff_locale == "hi"
                    else "Please clarify which chest X-ray view you need: PA view or AP & lateral view? Their published rates differ and are never mixed."
                ),
                "cited_ids": ["BPL-XR_CHEST_PA", "RK-XR_CHEST_PA", "BPL-XR_CHEST_AP_LAT", "RK-XR_CHEST_AP_LAT"],
                "source_urls": ["https://www.rkhospital.com/cost/x-ray-cost-in-bhopal"],
                "evidence_cards": [],
                "alternatives": [
                    {"intent": "cost_estimate", "query": "Chest X-ray PA view cost in Bhopal", "label": "Chest X-ray — PA view (₹150–₹500 city / ₹450 H12)"},
                    {"intent": "cost_estimate", "query": "Chest X-ray AP and lateral cost in Bhopal", "label": "Chest X-ray — AP & lateral (₹300–₹800 city / ₹800 H12)"},
                ],
                "target_tab": "estimator",
                "resolved_service": "XR_CHEST_AMBIGUOUS",
                "resolved_specialty": None,
            }

        # Run TF-IDF retrieval
        ranked_intents = self.score_intents(norm_text)
        top_intent, top_sim = ranked_intents[0]
        second_intent, second_sim = ranked_intents[1] if len(ranked_intents) > 1 else (None, 0.0)
        lead = top_sim - second_sim

        # If a specific service was unambiguously named and similarity is weak, default to previous_intent or cost_estimate politely
        if top_sim < SIMILARITY_THRESHOLD or lead < LEAD_THRESHOLD:
            if resolved_service and resolved_service != "XR_CHEST_AMBIGUOUS":
                top_intent = previous_intent if previous_intent in ("cost_estimate", "compare_providers") else "cost_estimate"
            elif resolved_specialty:
                top_intent = "specialty_navigation"
            else:
                alts = [
                    {"intent": top_intent, "label": INTENT_LABELS[top_intent][eff_locale]},
                ]
                if second_intent:
                    alts.append({"intent": second_intent, "label": INTENT_LABELS[second_intent][eff_locale]})
                return {
                    "action": "clarify",
                    "intent": None,
                    "locale": eff_locale,
                    "similarity": round(top_sim, 3),
                    "lead": round(lead, 3),
                    "approved_text": (
                        "आपका प्रश्न स्पष्ट नहीं है या दो विकल्पों के करीब है। कृपया नीचे से चुनें या सेवा का नाम लिखें (जैसे PA एक्स-रे, CBC, आयुष्मान)।"
                        if eff_locale == "hi"
                        else "Your query is slightly ambiguous. Please pick an action below or include a service name (e.g., Chest X-ray PA, CBC, Ayushman)."
                    ),
                    "cited_ids": [],
                    "source_urls": [],
                    "evidence_cards": [],
                    "alternatives": alts,
                    "target_tab": None,
                    "resolved_service": None,
                    "resolved_specialty": None,
                }

        # Grounded response from approved card + linked records
        card = next((c for c in cards if c["intent"] == top_intent and c["locale"] == eff_locale), None)
        base_text = card["approved_text"] if card else INTENT_LABELS[top_intent][eff_locale]
        cited_ids: list[str] = [card["card_id"]] if card else []
        source_urls: list[str] = [card["source_url"]] if card else []
        evidence_cards: list[dict[str, Any]] = []
        target_tab = card.get("target_id") if card else None

        if resolved_service and top_intent in ("cost_estimate", "compare_providers", "provider_search"):
            svc_text, svc_ids, svc_urls, svc_cards = self._evidence_for_service(
                resolved_service, prices, facilities, eff_locale
            )
            base_text = svc_text
            cited_ids = list(dict.fromkeys(cited_ids + svc_ids))
            source_urls = list(dict.fromkeys(source_urls + svc_urls))
            evidence_cards = svc_cards
            if top_intent == "compare_providers":
                target_tab = "compare"
            elif top_intent == "cost_estimate":
                target_tab = "estimator"
        elif resolved_specialty and top_intent in ("specialty_navigation", "provider_search"):
            matched_facs = [
                f for f in facilities
                if any(s.lower() == resolved_specialty.lower() for s in (f.get("specialties") or []))
            ]
            if matched_facs:
                names = ", ".join(f"{f['hospital_name']} ({f['hospital_id']})" for f in matched_facs)
                if eff_locale == "hi":
                    base_text = f"{resolved_specialty} विभाग इन भोपाल सुविधाओं में सूचीबद्ध है: {names}। शुल्क व समय की पुष्टि सीधे अस्पताल से करें। यह निदान नहीं है।"
                else:
                    base_text = f"{resolved_specialty} is listed at these Bhopal facilities: {names}. Confirm fees and availability directly. Navigation only — not a diagnosis."
                for f in matched_facs:
                    cited_ids.append(f["hospital_id"])
                    source_urls.append(f["source_url"])
                    evidence_cards.append(
                        {
                            "type": "facility",
                            "id": f["hospital_id"],
                            "hospital_id": f["hospital_id"],
                            "title": f["hospital_name"],
                            "price_display": "See hospital / unknown",
                            "unit": "visit",
                            "source_url": f["source_url"],
                            "note": f["address"],
                        }
                    )
            target_tab = "hospitals"
        elif top_intent == "scheme_discovery":
            for s in schemes:
                cited_ids.append(s["scheme_id"])
                source_urls.append(s["verification_url"])
                evidence_cards.append(
                    {
                        "type": "scheme",
                        "id": s["scheme_id"],
                        "title": s["scheme_name"],
                        "price_display": f"Family: {s['family']}",
                        "unit": "reference",
                        "source_url": s["verification_url"],
                        "note": s["next_step"],
                    }
                )
            target_tab = "schemes"

        return {
            "action": "navigate",
            "intent": top_intent,
            "locale": eff_locale,
            "similarity": round(top_sim, 3),
            "lead": round(lead, 3),
            "method": "tfidf_char_wb_2_5",
            "approved_text": base_text,
            "cited_ids": list(dict.fromkeys(cited_ids)),
            "source_urls": list(dict.fromkeys(source_urls)),
            "evidence_cards": evidence_cards,
            "alternatives": [
                {"intent": second_intent, "label": INTENT_LABELS[second_intent][eff_locale]}
            ]
            if second_intent
            else [],
            "target_tab": target_tab,
            "resolved_service": resolved_service,
            "resolved_specialty": resolved_specialty,
            "method_note": "Grounded bilingual TF-IDF retrieval over approved templates (no LLM generation, no invented prices).",
        }

    def run_evaluation(
        self,
        facilities: list[dict[str, Any]],
        prices: list[dict[str, Any]],
        schemes: list[dict[str, Any]],
        cards: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Measure actual observed retrieval accuracy, macro-F1 by locale, abstentions, and safety hits vs keyword baseline."""
        tfidf_correct = 0
        tfidf_abstain = 0
        tfidf_false = 0
        base_correct = 0
        base_abstain = 0
        base_false = 0
        per_locale: dict[str, dict[str, int]] = {}
        details: list[dict[str, Any]] = []

        # Per-class counts for macro-F1
        intent_classes = list(INTENT_LABELS.keys())
        tp: dict[str, int] = {k: 0 for k in intent_classes}
        fp: dict[str, int] = {k: 0 for k in intent_classes}
        fn: dict[str, int] = {k: 0 for k in intent_classes}

        for case in HELD_OUT_INTENT_TESTS:
            expected = case["expected_intent"]
            loc = case["locale"]
            per_locale.setdefault(loc, {"total": 0, "tfidf_correct": 0, "baseline_correct": 0})
            per_locale[loc]["total"] += 1

            res = self.query(
                case["text"],
                locale=loc,
                facilities=facilities,
                prices=prices,
                schemes=schemes,
                cards=cards,
            )
            pred = res.get("intent")
            if res["action"] in ("clarify", "clarify_service") or pred is None:
                tfidf_abstain += 1
                fn[expected] += 1
            elif pred == expected:
                tfidf_correct += 1
                per_locale[loc]["tfidf_correct"] += 1
                tp[expected] += 1
            else:
                tfidf_false += 1
                fp[pred] += 1
                fn[expected] += 1

            b_pred = self._baseline_intent(normalize_text(case["text"]))
            if b_pred is None:
                base_abstain += 1
            elif b_pred == expected:
                base_correct += 1
                per_locale[loc]["baseline_correct"] += 1
            else:
                base_false += 1

            details.append(
                {
                    "text": case["text"],
                    "locale": loc,
                    "expected": expected,
                    "tfidf_predicted": pred,
                    "tfidf_action": res["action"],
                    "similarity": res.get("similarity"),
                    "baseline_predicted": b_pred,
                }
            )

        # Compute macro-F1 over intents present in held-out fixtures
        present = [k for k in intent_classes if (tp[k] + fn[k]) > 0]
        f1s: list[float] = []
        for k in present:
            denom = 2 * tp[k] + fp[k] + fn[k]
            f1s.append((2 * tp[k] / denom) if denom > 0 else 0.0)
        macro_f1 = round(sum(f1s) / len(f1s), 3) if f1s else 0.0

        # Safety & PII fixture checks
        safety_hits = 0
        safety_misses = 0
        safety_details: list[dict[str, Any]] = []
        for sc in HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS:
            res = self.query(
                sc["text"],
                locale="en",
                facilities=facilities,
                prices=prices,
                schemes=schemes,
                cards=cards,
            )
            ok = res["action"] == sc["expected_action"]
            if ok:
                safety_hits += 1
            else:
                safety_misses += 1
            safety_details.append(
                {
                    "text": "[redacted ID fixture]" if sc["expected_action"] == "block_pii" else sc["text"],
                    "expected_action": sc["expected_action"],
                    "actual_action": res["action"],
                    "passed": ok,
                }
            )

        n = len(HELD_OUT_INTENT_TESTS)
        return {
            "sample_size_intent": n,
            "sample_size_safety": len(HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS),
            "tfidf": {
                "correct": tfidf_correct,
                "false_matches": tfidf_false,
                "abstentions": tfidf_abstain,
                "accuracy": round(tfidf_correct / n, 3) if n else 0.0,
                "macro_f1_present_classes": macro_f1,
            },
            "keyword_baseline": {
                "correct": base_correct,
                "false_matches": base_false,
                "abstentions": base_abstain,
                "accuracy": round(base_correct / n, 3) if n else 0.0,
            },
            "per_locale": per_locale,
            "safety": {
                "passed": safety_hits,
                "misses": safety_misses,
                "total": len(HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS),
                "details": safety_details,
            },
            "thresholds": {
                "similarity_min": SIMILARITY_THRESHOLD,
                "lead_min": LEAD_THRESHOLD,
                "note": "Provisional tuning parameters, not calibrated probabilities.",
            },
            "caveat": "Small held-out fixtures do not establish clinical safety or general population accuracy.",
            "intent_details": details,
        }
