"""Focused bilingual query analysis: English (en), Hindi (hi), and Hinglish (romanized Hindi).

Keeping retrieval strictly focused on English and Hindi/Hinglish eliminates cross-script
noise and produces sharper hybrid retrieval rankings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.retrieval import (
    correct_and_normalize,
    detect_locale,
    extract_budget_inr,
    normalize_text,
    resolve_district,
    resolve_service_key,
    resolve_specialty,
)

# Focused EN / Hinglish / Hindi (Devanagari) glossary -> canonical retrieval concepts
CROSS_LANG_GLOSSARY: dict[str, str] = {
    # Hinglish / Roman-Hindi
    "kharcha": "cost price tariff",
    "kharch": "cost price tariff",
    "kitna": "cost price",
    "kitne": "cost price",
    "paisa": "cost price",
    "rupaye": "INR cost price",
    "daam": "price tariff",
    "shulk": "fee charge tariff",
    "fee": "fee charge price",
    "aspatal": "hospital",
    "dawa": "medicine",
    "dawai": "medicine",
    "ilaj": "treatment care",
    "jaanch": "test diagnostic lab",
    "janch": "test diagnostic lab",
    "khoon": "blood cbc",
    "yojana": "scheme programme government",
    "ayushman": "ayushman pmjay health scheme",
    "bima": "insurance policy coverage",
    "sasta": "affordable lowest price",
    "mri": "mri scan radiology imaging",
    "xray": "x-ray radiology imaging",
    "x-ray": "x-ray radiology imaging",
    "cbc": "complete blood count cbc lab test",
    "ecg": "electrocardiogram ecg heart test",
    "hba1c": "hemoglobin a1c diabetes blood test",
    "lft": "liver function test bilirubin",
    "cmp": "comprehensive metabolic panel",
    "bmp": "basic metabolic panel",
    "tsh": "thyroid stimulating hormone tsh test",
    "creatinine": "creatinine kidney function test",
    "vitamin": "vitamin d test deficiency",
    "iron": "iron anemia blood test",
    "platelet": "platelet count cbc blood test",
    "kamra": "room ward bed charge",
    "bharti": "admission inpatient ipd",
    "sugar": "diabetes blood glucose hba1c",
    "madhumeh": "diabetes blood glucose hba1c",
    "bp": "hypertension high blood pressure",
    "dengue": "dengue fever platelet mosquito",
    "malaria": "malaria fever mosquito",
    "tb": "tuberculosis tb lung",
    "dama": "asthma breathing lung",
    "motiabind": "cataract eye surgery",
    "hernia": "hernia surgery",
    "appendix": "appendicitis surgery",
    "pathri": "kidney stones gallstones",
    "dil": "cardiology heart cardiovascular",
    "haddi": "orthopaedics bone joint",
    "aankh": "ophthalmology eye cataract",
    "pet": "gastroenterology stomach liver",
    "gurda": "nephrology kidney creatinine",
    "kidney": "nephrology kidney chronic kidney disease creatinine",
    "pregnancy": "prenatal care maternal delivery",
    "delivery": "maternal mortality prenatal care delivery jssk",
    "teeka": "immunization vaccine child",
    "vaccine": "immunization coverage vaccine",

    # Hindi (Devanagari)
    "खर्च": "cost price tariff",
    "कीमत": "cost price tariff",
    "शुल्क": "fee charge tariff",
    "अस्पताल": "hospital",
    "जांच": "test diagnostic lab",
    "जाँच": "test diagnostic lab",
    "योजना": "scheme programme government",
    "आयुष्मान": "ayushman pmjay health scheme",
    "बीमा": "insurance policy coverage",
    "एमआरआई": "mri scan radiology imaging",
    "सीबीसी": "complete blood count cbc lab test",
    "लीवर": "liver function test bilirubin",
    "शुगर": "diabetes hemoglobin a1c glucose",
    "मधुमेह": "diabetes hemoglobin a1c glucose",
    "ब्लड प्रेशर": "hypertension high blood pressure",
    "रक्तचाप": "hypertension high blood pressure",
    "डेंगू": "dengue fever platelet",
    "मलेरिया": "malaria fever",
    "टीबी": "tuberculosis tb",
    "क्षयरोग": "tuberculosis tb",
    "अस्थमा": "asthma breathing",
    "दमा": "asthma breathing",
    "निमोनिया": "pneumonia lung",
    "मोतियाबिंद": "cataract eye surgery",
    "हर्निया": "hernia surgery",
    "अपेंडिक्स": "appendicitis surgery",
    "पथरी": "kidney stones gallstones",
    "हार्ट अटैक": "heart attack cardiovascular",
    "स्ट्रोक": "stroke brain",
    "एनीमिया": "anemia iron hemoglobin",
    "खून की कमी": "anemia iron hemoglobin",
    "थायराइड": "thyroid tsh test",
    "किडनी": "kidney nephrology creatinine",
    "गर्भावस्था": "prenatal care maternal delivery",
    "प्रसव": "maternal prenatal care delivery jssk",
    "टीकाकरण": "immunization coverage vaccine",
    "इलाज": "treatment care",
    "उपचार": "treatment care",
    "रक्त": "blood cbc",
    "हड्डी": "orthopaedics bone joint",
    "आंख": "ophthalmology eye",
    "नेत्र": "ophthalmology eye",
    "दिल": "cardiology heart cardiovascular",
    "हृदय": "cardiology heart cardiovascular",
    "भोपाल": "bhopal",
    "इंदौर": "indore",
    "ग्वालियर": "gwalior",
    "जबलपुर": "jabalpur",
    "उज्जैन": "ujjain",
    "रीवा": "rewa",
    "सागर": "sagar",
    "सतना": "satna",
    "देवास": "dewas",
    "रतलाम": "ratlam",
}

INTENT_CATEGORY_HINTS: dict[str, list[str]] = {
    "cost_estimate": ["hospital_pricing", "diagnostic_services", "hospital_profiles"],
    "provider_search": ["hospital_profiles", "hospital_services", "hospital_pricing"],
    "compare_providers": ["hospital_profiles", "hospital_pricing", "hospital_services"],
    "scheme_discovery": ["government_healthcare", "insurance_documents"],
    "diagnostic_info": ["diagnostic_services", "medical_guidelines"],
    "insurance_info": ["insurance_documents", "government_healthcare"],
    "medical_guideline": ["medical_guidelines", "diagnostic_services"],
    "specialty_navigation": ["hospital_profiles", "hospital_services"],
    "care_planning": ["government_healthcare", "hospital_pricing"],
}


@dataclass
class AnalyzedQuery:
    raw_query: str
    normalized_query: str
    expanded_query: str
    detected_language: str  # en | hi | hinglish
    reply_locale: str  # en | hi
    district: str | None = None
    service_key: str | None = None
    specialty: str | None = None
    budget_inr: float | None = None
    inferred_intent: str = "general_rag"
    preferred_collections: list[str] = field(default_factory=list)
    corrections: list[str] = field(default_factory=list)


def detect_query_language(text: str) -> str:
    dev = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    latin = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    if dev > 0 and dev >= latin * 0.4:
        return "hi"
    hinglish_markers = {
        "mein", "me", "ka", "ki", "ke", "kya", "hai", "hain", "kitna", "kitne",
        "kharcha", "kharch", "kaunsa", "kaunse", "kaunsi", "batao", "sasta",
        "karwane", "karwana", "hoga", "chahiye", "milega", "yojana", "aspatal",
        "mere", "paas", "wala", "dono", "iska", "ilaj", "jaanch", "hota",
    }
    toks = set(re.findall(r"[a-z]+", text.lower()))
    if len(toks & hinglish_markers) >= 1 and (
        len(toks & hinglish_markers) >= 2
        or "mein" in toks
        or "kitna" in toks
        or "kharcha" in toks
        or "hota" in toks
    ):
        return "hinglish"
    return "en"


def analyze_multilingual_query(raw_query: str, *, requested_locale: str = "en") -> AnalyzedQuery:
    lang = detect_query_language(raw_query)
    reply_locale = detect_locale(raw_query, fallback=requested_locale)
    norm_raw = normalize_text(raw_query)
    corrected, corrections = correct_and_normalize(norm_raw)
    base_text = corrected or norm_raw

    district = resolve_district(norm_raw) or resolve_district(base_text)
    service_key = resolve_service_key(base_text) or resolve_service_key(norm_raw)
    specialty = resolve_specialty(base_text) or resolve_specialty(norm_raw)
    budget = extract_budget_inr(base_text)

    expansions: list[str] = [base_text]
    if district:
        expansions.append(district.lower())
    if service_key:
        expansions.append(service_key.lower().replace("_", " "))
    if specialty:
        expansions.append(specialty.lower())

    tokens = re.findall(r"[\w\u0900-\u097f-]+", base_text)
    for tok in tokens:
        if tok in CROSS_LANG_GLOSSARY:
            expansions.append(CROSS_LANG_GLOSSARY[tok])
    for k, v in CROSS_LANG_GLOSSARY.items():
        if not k.isascii() and k in raw_query:
            expansions.append(v)

    expanded = " ".join(dict.fromkeys(" ".join(expansions).split()))

    low = expanded.lower()
    if any(w in low for w in ("scheme", "pmjay", "pm-jay", "ayushman", "niramayam", "jssk", "rbsk", "yojana", "helpline", "14555", "beneficiary")):
        intent = "scheme_discovery"
    elif any(w in low for w in ("insurance", "policy", "irdai", "cashless", "claim", "pre-auth", "coverage", "financial assistance", "patient rights")):
        intent = "insurance_info"
    elif any(w in low for w in ("cbc", "hba1c", "liver function", "lft", "cmp", "bmp", "cholesterol", "tsh", "thyroid", "creatinine", "vitamin d", "iron", "platelet", "hemoglobin", "haemoglobin", "electrocardiogram", "glucose")):
        intent = "diagnostic_info"
    elif any(w in low for w in ("diabetes", "hypertension", "tuberculosis", "dengue", "malaria", "asthma", "pneumonia", "chronic kidney", "cataract", "appendicitis", "hernia", "gallstones", "heart attack", "stroke", "anemia", "kidney stones", "prenatal", "immunization", "maternal", "guideline", "protocol", "who ")):
        intent = "medical_guideline"
    elif any(w in low for w in ("cost", "price", "tariff", "rate", "charge", "fee", "kharch", "kitna", "budget", "room", "mri")):
        intent = "cost_estimate"
    elif any(w in low for w in ("compare", "vs", "cheaper", "cheapest", "sasta", "farak", "difference")):
        intent = "compare_providers"
    elif specialty:
        intent = "specialty_navigation"
    elif any(w in low for w in ("hospital", "clinic", "doctor", "near", "address", "aspatal", "bhopal", "indore", "jabalpur", "gwalior", "ujjain")):
        intent = "provider_search"
    else:
        intent = "general_rag"

    cols = list(
        INTENT_CATEGORY_HINTS.get(
            intent,
            [
                "government_healthcare",
                "hospital_profiles",
                "hospital_services",
                "hospital_pricing",
                "diagnostic_services",
                "medical_guidelines",
                "insurance_documents",
            ],
        )
    )
    return AnalyzedQuery(
        raw_query=raw_query,
        normalized_query=base_text,
        expanded_query=expanded,
        detected_language=lang,
        reply_locale=reply_locale,
        district=district,
        service_key=service_key,
        specialty=specialty,
        budget_inr=budget,
        inferred_intent=intent,
        preferred_collections=cols,
        corrections=corrections,
    )
