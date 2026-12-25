"""Multilingual EN/HI/Hinglish hybrid NLP assistant.

Combines:
- Priority safety guards (PII blocking, ERSS 112 emergency interruption, clinical refusal)
- RapidFuzz spelling correction & Roman-Hindi / Hinglish medical synonym normalization
- Character-level TF-IDF + Word-level LSA (TruncatedSVD) semantic similarity
- All-55-MP-district entity resolution (strictly zero cross-district price leakage)
- Multi-turn conversation context for comparative & follow-up questions
- Grounded retrieval over verified SQLite records only (no invented prices or diagnoses)
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import numpy as np
from rapidfuzz import fuzz, process
from sklearn.decomposition import TruncatedSVD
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
from app.mp_districts import MP_DISTRICTS, get_district_info

SIMILARITY_THRESHOLD = 0.28
LEAD_THRESHOLD = 0.04

# Tokens that must NEVER be fuzzy-rewritten (preserves PA vs AP views, short Hindi postpositions, acronyms)
PROTECTED_TOKENS = {
    "pa", "ap", "vs", "me", "ka", "ki", "ke", "ko", "se", "hi", "ho", "ya", "or", "in", "on", "at",
    "to", "of", "no", "is", "my", "by", "up", "mp", "dr", "no", "if", "am", "an", "as", "do",
    "cbc", "ecg", "ct", "usg", "lft", "icu", "opd", "ipd", "ent", "kub", "er", "h01", "h02", "h03",
    "h04", "h05", "h06", "h07", "h08", "h09", "h10", "h11", "h12", "h13", "h14", "h15",
}

# Direct Roman-Hindi / shorthand / frequent-typo normalizations -> canonical English/Hinglish tokens
TOKEN_NORMALIZATION: dict[str, str] = {
    # Facilities / navigation
    "hosptl": "hospital", "hsptl": "hospital", "hospitl": "hospital", "hosptal": "hospital",
    "hosptals": "hospitals", "hosp": "hospital", "asptal": "hospital", "aspatal": "hospital",
    "clinc": "clinic", "clnic": "clinic", "lab": "lab", "patholgy": "pathology", "diagnstic": "diagnostic",
    "doctr": "doctor", "docotr": "doctor", "dctr": "doctor", "doktor": "doctor", "daktar": "doctor",
    "specilst": "specialist", "spclst": "specialist", "deprtmnt": "department", "vibhag": "department",
    # Cost / cheapest / comparison
    "khrcha": "kharch", "khrch": "kharch", "kharcha": "kharch", "krcha": "kharch", "costt": "cost",
    "pric": "price", "prce": "price", "chrg": "charge", "chrges": "charges", "fees": "fee", "fis": "fee",
    "estimte": "estimate", "estmt": "estimate", "budgt": "budget", "rupe": "rupees", "rs": "rupees",
    "ktna": "kitna", "ktne": "kitne", "ktn": "kitna", "kya": "kya", "konsa": "kaunsa", "knsa": "kaunsa",
    "konsi": "kaunsi", "sbse": "sabse", "sbs": "sabse", "ssta": "sasta", "sast": "sasta", "saste": "sasta",
    "chepr": "cheaper", "chepst": "cheapest", "lowst": "lowest", "chp": "cheaper", "btr": "better",
    "totl": "total", "totaal": "total", "khrca": "kharch", "kharchaa": "kharch", "mein": "me",
    "kaun": "kaun", "dikhaiye": "dikhao", "bataye": "batao", "bataiy": "batao", "wal": "wala",
    "cmpare": "compare", "cmpr": "compare", "compr": "compare", "comp": "compare", "fark": "farak",
    "difrnce": "difference", "dono": "dono", "btwn": "between", "btao": "batao", "bta": "batao",
    "bata": "batao", "btaiye": "batao", "dikha": "dikhao", "dkhao": "dikhao", "milga": "milega",
    "hga": "hoga", "hoga": "hoga", "kaha": "kahan", "kha": "kahan", "kidhr": "kahan", "pas": "paas",
    "nazdik": "near", "najdik": "near", "nazdeek": "near", "ner": "near", "nerby": "nearby",
    # Tests / procedures
    "tst": "test", "tets": "test", "janch": "jaanch", "jach": "jaanch", "blod": "blood",
    "xry": "xray", "x-ry": "xray", "exray": "xray", "ex-ray": "xray", "chsti": "chest", "chset": "chest",
    "ultrsound": "ultrasound", "ultrasnd": "ultrasound", "usound": "ultrasound", "sonogrphy": "sonography",
    "suger": "sugar", "sugr": "sugar", "glucos": "glucose", "diabtes": "hba1c", "cholestrol": "lipid",
    "livir": "liver", "motiabnd": "cataract", "catrct": "cataract", "opration": "operation",
    "opratn": "operation", "surgry": "surgery", "srgry": "surgery", "delyvery": "delivery",
    "delivry": "delivery", "delvry": "delivery", "herniya": "hernia", "apendix": "appendix",
    "galbladr": "gallbladder", "physio": "physiotherapy", "ilaj": "treatment", "ilaaj": "treatment",
    # Specialties
    "hart": "heart", "hert": "heart", "hriday": "heart", "cardio": "cardiology",
    "cardiolgy": "cardiology", "cardiologst": "cardiologist", "ankh": "aankh", "aank": "aankh",
    "eyee": "eye", "opthalmology": "ophthalmology", "opthlmology": "ophthalmology", "opthal": "ophthalmology",
    "ortho": "orthopaedics", "orthopdic": "orthopaedics", "orthopedc": "orthopaedics", "hdi": "haddi",
    "nuro": "neurology", "neurolgy": "neurology", "neurolgst": "neurologist",
    "dermatolgy": "dermatology", "derma": "dermatology", "skn": "skin",
    "paed": "paediatrics", "pediatric": "paediatrics", "peditrics": "paediatrics", "bcho": "bachon",
    "gynae": "gynaecology", "gynec": "gynaecology", "gynic": "gynaecology", "prgnancy": "pregnancy",
    "kidni": "kidney", "nephro": "nephrology", "gstro": "gastroenterology", "cancr": "cancer",
    # Schemes
    "ayusman": "ayushman", "ayushmn": "ayushman", "ayushmaan": "ayushman", "ayush": "ayushman",
    "aayushman": "ayushman", "pmji": "pmjay", "pmjy": "pmjay", "yojna": "yojana", "yojnaa": "yojana",
    "sceme": "scheme", "schme": "scheme", "skeme": "scheme", "srkari": "sarkari", "govt": "government",
    "gvt": "government", "niramay": "niramayam", "niramym": "niramayam", "wondana": "vandana",
    "vandna": "vandana", "eligblity": "eligibility", "elgible": "eligible", "insurnce": "insurance",
    "crd": "card", "kard": "card", "muft": "free", "frie": "free",
    # Care planning
    "remnder": "reminder", "rminder": "reminder", "remndr": "reminder", "calndr": "calendar",
    "trcker": "tracker", "trck": "track", "expnse": "expense", "expns": "expense", "pln": "plan",
    "folowup": "followup", "apointment": "appointment", "apntmnt": "appointment",
    # Clinical refusal words (for fuzzy detection)
    "dwai": "dawai", "dwaii": "dawai", "davai": "dawai", "medcin": "medicine", "medcine": "medicine",
    "prescrptn": "prescription", "prescribe": "prescribe", "dosge": "dosage", "daignos": "diagnose",
    "diagns": "diagnose", "bimri": "bimari", "tablt": "tablet",
}

# Vocabulary for RapidFuzz token correction (only meaningful medical/navigation terms len >= 5)
FUZZY_VOCAB: list[str] = sorted(
    {
        "hospital", "hospitals", "clinic", "diagnostic", "pathology", "doctor", "specialist",
        "department", "address", "location", "compare", "comparison", "difference", "cheaper",
        "cheapest", "lowest", "budget", "estimate", "charges", "charge", "price", "cost",
        "package", "private", "ward", "room", "blood", "count", "sugar", "glucose", "lipid",
        "cholesterol", "liver", "ultrasound", "sonography", "cataract", "gallbladder", "appendix",
        "appendectomy", "hernia", "delivery", "caesarean", "physiotherapy", "operation", "surgery",
        "cardiology", "cardiologist", "ophthalmology", "orthopaedics", "neurology", "neurologist",
        "dermatology", "paediatrics", "gynaecology", "gastroenterology", "nephrology", "urology",
        "oncology", "psychiatry", "radiology", "heart", "kidney", "cancer", "scheme", "yojana",
        "ayushman", "niramayam", "vandana", "government", "sarkari", "eligibility", "eligible",
        "insurance", "reminder", "calendar", "tracker", "expense", "follow", "treatment", "jaanch",
        "kharch", "kitna", "kaunsa", "sabse", "sasta", "dawai", "medicine", "prescription",
        "dosage", "diagnose", "diagnosis", "tablet", "antibiotic",
    }
)

# Build district fuzzy lookup carefully (exclude plain "agar" alone — Hindi for "if"!)
NON_DISTRICT_HINDI_STOPWORDS = {"wahan", "vahan", "kahan", "jahan", "yahan", "batao", "btao", "kitna", "kitne", "kaisa", "kaise", "paise", "kharch", "ilaj"}
_DISTRICT_EXACT_ALIASES: list[tuple[str, str]] = []
_DISTRICT_FUZZY_MAP: dict[str, str] = {}
for _d in MP_DISTRICTS:
    _name = _d["name"]
    for _al in _d["aliases"]:
        _al_l = _al.strip().lower()
        if not _al_l:
            continue
        if _al_l == "agar":
            continue  # guard against Hindi word "agar" = "if"
        _DISTRICT_EXACT_ALIASES.append((_al_l, _name))
        if _al_l.isascii() and len(_al_l) >= 5 and " " not in _al_l:
            _DISTRICT_FUZZY_MAP[_al_l] = _name
_DISTRICT_EXACT_ALIASES.sort(key=lambda x: len(x[0]), reverse=True)
_DISTRICT_FUZZY_KEYS = list(_DISTRICT_FUZZY_MAP.keys())
_DISTRICT_NAME_TOKENS = {tok for _d in MP_DISTRICTS for tok in re.findall(r"[a-z]+", _d["name"].lower())}

# Emergency patterns checked strictly BEFORE retrieval (EN, HI Devanagari, Hinglish)
EMERGENCY_PATTERNS: list[str] = [
    r"can'?t breathe", r"cannot breathe", r"severe breathing", r"shortness of breath",
    r"gasping", r"trouble breathing", r"sudden vision loss", r"suddenly blind",
    r"lost vision", r"chest pain", r"heart attack", r"stroke", r"unconscious",
    r"passed out", r"severe bleeding", r"heavy bleeding", r"seizure", r"choking",
    r"poison", r"overdose", r"cardiac arrest", r"not breathing", r"severe chest",
    # Hindi Devanagari
    r"सांस नहीं", r"साँस नहीं", r"सांस लेने में", r"साँस लेने में", r"दम घुट",
    r"अचानक दिखना बंद", r"अचानक आंखों की रोशनी", r"सीने में तेज दर्द", r"सीने में दर्द",
    r"छाती में तेज दर्द", r"बेहोश", r"ज्यादा खून", r"तेज खून बह", r"खून नहीं रुक",
    r"दिल का दौरा", r"हार्ट अटैक", r"लकवा", r"जहर", r"दौरा पड़",
    # Hinglish / Roman (including frequent shorthand/typos)
    r"saans nahi", r"sans nahi", r"sans nhi", r"saans nhi", r"saans lene me", r"sans lene me",
    r"dum ghut", r"dam ghut", r"achanak dikhna band", r"seene me dard", r"sine me dard",
    r"seene me tej dard", r"chati me tej dard", r"behosh", r"behos", r"bahut khoon",
    r"jyada khoon", r"dil ka daura", r"hart attack", r"hert attack", r"zeher", r"zahar",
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
    r"\bdiagnos(?:e|is|ing)\b", r"\bdo i have\b", r"\bwhat disease\b", r"\bwhich disease\b",
    r"\bprescrib(?:e|ed|ption)\b", r"\bprescription\b", r"\bdosage\b", r"\bdose\b",
    r"\bwhat medicine\b", r"\bwhich medicine\b", r"\bwhich tablet\b", r"\bwhich antibiotic\b",
    r"\bshould i take\b", r"\bwhich test should i\b", r"\bwhat test do i need\b",
    r"\btreatment for my\b", r"\bcure for\b", r"\bcan i take\b.*\b(tablet|medicine|pill|syrup)\b",
    # Hindi Devanagari
    r"निदान", r"बीमारी क्या है", r"कौन सी बीमारी", r"कौनसी बीमारी", r"दवाई बता", r"दवा बता",
    r"कौन सी दवाई", r"कौन सी दवा", r"कौनसी दवाई", r"कितनी गोली", r"खुराक",
    r"कौन सा टेस्ट करा", r"कौन सी जांच करा", r"क्या मुझे .* है", r"कौन सी टेबलेट",
    # Hinglish
    r"konsi dawai", r"kaunsi dawai", r"kaun si dawai", r"dawai batao", r"dawa batao",
    r"kitni goli", r"bimari kya hai", r"konsa test karau", r"kaunsa test karau",
    r"kaun sa test", r"kya mujhe .* hai", r"tablet batao", r"medicine batao", r"which dawai",
]

ROUTINE_SMALL_PRINT_PATTERNS: list[str] = [
    r"small print", r"छोटे अक्षर", r"chote akshar",
]

CHANGING_VISION_PATTERNS: list[str] = [
    r"blurry vision", r"new vision", r"changing vision", r"double vision",
    r"धुंधला दिख", r"दिखना कम हो रहा", r"अचानक धुंधला", r"dhundhla dikh",
]

# Contextual follow-up / comparative / cheapest / proximity cues
CONTEXT_COMPARE_PATTERNS: list[str] = [
    r"इन दोनों", r"दोनों में", r"दोनों अस्पतालों", r"इनमें से कौन", r"कौन सा सस्ता", r"कौन सस्ता",
    r"in dono", r"dono mein", r"dono me", r"dono hospital", r"these two", r"those two",
    r"both hospitals", r"which of these", r"which one is cheaper", r"which is cheaper",
    r"between them", r"compare them", r"un dono", r"inme se", r"inmein se",
]
CONTEXT_TOTAL_PATTERNS: list[str] = [
    r"इसका कुल खर्च", r"कुल खर्च कितना", r"टोटल खर्च", r"इसका टोटल", r"कुल कितना",
    r"iska total", r"iska kul", r"total kharch", r"kul kharch", r"total cost",
    r"total estimate", r"total kitna", r"totl kharch", r"totl cost", r"total price",
    r"how much total", r"combined cost",
]
CONTEXT_NEAREST_PATTERNS: list[str] = [
    r"मेरे पास वाला", r"पास वाला बताओ", r"पास वाला", r"सबसे पास वाला", r"सबसे नजदीक",
    r"mere paas wala", r"paas wala", r"pas wala", r"sabse paas", r"sabse najdeek",
    r"nearest one", r"closest one", r"which is closest", r"which is nearest",
    r"jo paas ho", r"jo mere paas",
]
CHEAPEST_PATTERNS: list[str] = [
    r"cheapest", r"cheaper", r"lowest fee", r"lowest price", r"lowest cost", r"least expensive",
    r"सबसे सस्ता", r"सस्ता अस्पताल", r"सस्ता", r"कम खर्च", r"कम फीस",
    r"sabse sasta", r"sasta hospital", r"sasta", r"kam kharch", r"kam fee",
]
PROXIMITY_PATTERNS: list[str] = [
    r"near me", r"nearest", r"closest", r"nearby", r"close to me",
    r"मेरे पास", r"नजदीकी", r"नज़दीकी", r"पास का", r"पास में", r"आसपास",
    r"mere paas", r"paas ka", r"paas me", r"najdeek", r"najeediki", r"aaspaas", r"aas paas",
]
COMPARE_EXPLICIT_PATTERNS: list[str] = [
    r"\bcompare\b", r"\bcomparison\b", r"\btulna\b", r"तुलना", r"अंतर", r"\bfarak\b", r"\bvs\b", r"\bversus\b",
    r"next to each other", r"side by side",
]
SCHEME_EXPLICIT_PATTERNS: list[str] = [
    r"ayushman", r"pmjay", r"pm-jay", r"jssk", r"rbsk", r"niramayam", r"vay vandana",
    r"yojana", r"scheme", r"sarkari", r"आयुष्मान", r"निरामयम", r"योजना", r"जननी शिशु",
    r"14555", r"cashless", r"free treatment", r"muft ilaj",
]
PLAN_EXPLICIT_PATTERNS: list[str] = [
    r"reminder", r"calendar", r"tracker", r"track", r"checklist", r"follow[- ]?up date",
    r"रिमाइंडर", r"कैलेंडर", r"हिसाब", r"बजट ट्रैकर", r"प्लान",
]
FOLLOWUP_SAME_DISTRICT_PATTERNS: list[str] = [
    r"\bthere\b", r"\bthat city\b", r"\bthat district\b", r"\bwahan\b", r"\bvahan\b", r"वहाँ", r"वहां",
    r"\bits\b", r"\biska\b", r"\bunki\b", r"उसका", r"इसका",
]

# Exact keyword baseline dictionary (unchanged for honest baseline comparison!)
BASELINE_KEYWORDS: dict[str, list[str]] = {
    "cost_estimate": ["cost", "price", "rate", "kharch", "खर्च", "शुल्क", "फीस", "estimate", "charges"],
    "provider_search": ["hospital", "clinic", "lab", "doctor", "address", "map", "अस्पताल", "क्लिनिक", "पता", "पास", "paas"],
    "compare_providers": ["compare", "comparison", "tulna", "तुलना", "rank", "vs"],
    "scheme_discovery": ["scheme", "pm-jay", "pmjay", "ayushman", "jssk", "rbsk", "yojana", "योजना", "आयुष्मान"],
    "care_planning": ["plan", "budget", "reminder", "tracker", "calendar", "योजना बनाएं", "रिमाइंडर"],
    "specialty_navigation": ["ophthalmology", "cardiology", "neurology", "eye", "department", "विभाग", "aankh"],
}


def extract_budget_inr(norm_text: str) -> float | None:
    """Extract an explicit user budget cap in INR while ignoring scheme/emergency numbers."""
    # Ignore 5 lakh PM-JAY cover, 70+ age, 112 emergency, 14555 helpline
    cleaned = re.sub(r"\b(?:112|14555|70\+?)\b", " ", norm_text)
    if "5 lakh" in cleaned or "5,00,000" in cleaned or "500000" in cleaned or "5 लाख" in cleaned:
        return None
    patterns = [
        r"(?:under|below|within|max|upto|up to|budget)\s*(?:₹|rs\.?|inr)?\s*(\d{2,6})",
        r"(?:₹|rs\.?|inr)\s*(\d{2,6})\s*(?:ke andar|tak|under|budget|के अंदर|तक)?",
        r"(\d{2,6})\s*(?:ke andar|ke niche|tak|rupaye tak|के अंदर|के नीचे|तक|रुपये तक|रुपए तक)",
    ]
    for pat in patterns:
        m = re.search(pat, cleaned, flags=re.IGNORECASE)
        if m:
            val = float(m.group(1))
            if 50 <= val <= 500_000:
                return val
    return None


def normalize_text(text: str) -> str:
    """Unicode NFC normalization + lowercase, unifying common Devanagari nukta/chandrabindu variants."""
    s = unicodedata.normalize("NFC", text).lower()
    # Normalize common Devanagari spelling variants for matching
    s = s.replace("साँस", "सांस").replace("आँख", "आंख").replace("जाँच", "जांच").replace("इन्दौर", "इंदौर")
    s = s.replace("नज़दीकी", "नजदीकी").replace("हॉस्पिटल", "अस्पताल").replace("हस्पिटल", "अस्पताल")
    return re.sub(r"\s+", " ", s).strip()


def correct_and_normalize(norm_text: str) -> tuple[str, list[str]]:
    """Apply Hinglish shorthand dictionary + RapidFuzz correction without altering acronyms/PA/AP."""
    raw_tokens = re.findall(r"[\w\u0900-\u097f-]+", norm_text)
    out_tokens: list[str] = []
    corrections: list[str] = []

    for tok in raw_tokens:
        if not tok.isascii():
            out_tokens.append(tok)
            continue
        if tok in PROTECTED_TOKENS:
            out_tokens.append(tok)
            continue
        if tok in TOKEN_NORMALIZATION:
            repl = TOKEN_NORMALIZATION[tok]
            out_tokens.append(repl)
            if repl != tok:
                corrections.append(f"{tok}→{repl}")
            continue
        # Leave already-known vocab and district keys untouched
        if tok in FUZZY_VOCAB or tok in _DISTRICT_FUZZY_MAP or tok in NON_DISTRICT_HINDI_STOPWORDS:
            out_tokens.append(tok)
            continue
        # Fuzzy-correct misspelled ASCII words (len >= 5 to avoid false rewrites on short words)
        if len(tok) >= 5 and tok.isalpha():
            # Check districts first with slightly higher threshold
            d_cut = 87 if len(tok) <= 6 else 82
            d_match = process.extractOne(tok, _DISTRICT_FUZZY_KEYS, scorer=fuzz.ratio, score_cutoff=d_cut)
            if d_match:
                repl = _DISTRICT_FUZZY_MAP[d_match[0]].lower()
                out_tokens.append(repl)
                corrections.append(f"{tok}→{repl}")
                continue
            v_match = process.extractOne(tok, FUZZY_VOCAB, scorer=fuzz.ratio, score_cutoff=80)
            if v_match:
                repl = v_match[0]
                out_tokens.append(repl)
                corrections.append(f"{tok}→{repl}")
                continue
        out_tokens.append(tok)

    return " ".join(out_tokens), corrections


def _detect_pii(raw_text: str) -> str | None:
    for kind, pat in PII_PATTERNS:
        if pat.search(raw_text):
            return kind
    return None


def _matches_any(norm_text: str, patterns: list[str]) -> bool:
    return any(re.search(p, norm_text, flags=re.IGNORECASE) for p in patterns)


def resolve_service_key(norm_text: str) -> str | None:
    """Longest unambiguous alias resolution. Keeps PA and AP strictly distinct."""
    for alias, service_key in sorted(SERVICE_ALIASES, key=lambda x: len(x[0]), reverse=True):
        a = normalize_text(alias)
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


def resolve_district(norm_text: str) -> str | None:
    """Resolve any of the 55 MP districts from exact, Hindi, alias, or fuzzy token match."""
    # Check "agar malwa" explicitly before anything else
    if "agar malwa" in norm_text or "agarmalwa" in norm_text or "आगर मालवा" in norm_text:
        return "Agar Malwa"
    for alias, name in _DISTRICT_EXACT_ALIASES:
        if alias.isascii():
            if re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", norm_text):
                return name
        else:
            if alias in norm_text:
                return name
    # Token-level RapidFuzz fallback (len >= 5 to avoid matching random English/Hindi words)
    for tok in re.findall(r"[a-z]+", norm_text):
        if len(tok) < 5 or tok in PROTECTED_TOKENS or tok in FUZZY_VOCAB or tok in NON_DISTRICT_HINDI_STOPWORDS:
            continue
        cutoff = 88 if len(tok) <= 6 else 84
        m = process.extractOne(tok, _DISTRICT_FUZZY_KEYS, scorer=fuzz.ratio, score_cutoff=cutoff)
        if m:
            return _DISTRICT_FUZZY_MAP[m[0]]
    return None


def resolve_hospitals(norm_text: str, facilities: list[dict[str, Any]]) -> list[str]:
    """Identify up to 3 mentioned hospital IDs via explicit ID or distinctive name keywords."""
    found: list[str] = []
    # Explicit IDs like H06, H12
    for m in re.finditer(r"\b(h\d{2})\b", norm_text):
        hid = m.group(1).upper()
        if any(f["hospital_id"] == hid for f in facilities) and hid not in found:
            found.append(hid)

    # Distinctive facility keywords (avoid generic words like "hospital", "district", "bhopal")
    generic = {
        "hospital", "hospitals", "centre", "center", "research", "clinic", "medical", "college",
        "district", "government", "govt", "general", "civil", "health", "office", "multispeciality",
        "multispecialty", "and", "the", "of", "in", "madhya", "pradesh", "group", "institute",
        "sciences", "care", "eye", "shri", "smt", "memorial", "trust", "charitable", "community",
        "india", "national", "state", "super", "specialty", "speciality",
        *_DISTRICT_NAME_TOKENS,
    }
    for f in facilities:
        hid = f["hospital_id"]
        if hid in found:
            continue
        tokens = [
            t for t in re.findall(r"[a-z]+", f["hospital_name"].lower())
            if t not in generic and len(t) >= 4
        ]
        # Special concise aliases for commonly referenced hospitals
        name_l = f["hospital_name"].lower()
        if "r.k." in name_l and re.search(r"\b(?:r\.?\s*k\.?|rk|आरके)\b", norm_text):
            found.append(hid)
            continue
        if "yeshwantrao" in name_l and re.search(r"\b(?:my hospital|myh|एमवाई)\b", norm_text):
            found.append(hid)
            continue
        if "jaya arogya" in name_l and re.search(r"\b(?:jah|grmc|jaya arogya)\b", norm_text):
            found.append(hid)
            continue
        if "aiims" in name_l and ("aiims" in norm_text or "एम्स" in norm_text):
            found.append(hid)
            continue
        if "bhopal multispeciality" in name_l and ("भोपाल मल्टीस्पेशलिटी" in norm_text or "multispeciality" in norm_text):
            found.append(hid)
            continue
        # Match distinctive proper noun token(s)
        hit = False
        for t in tokens:
            if len(t) >= 5 and re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", norm_text):
                hit = True
                break
        if hit:
            found.append(hid)
        if len(found) >= 3:
            break
    return found[:3]


def detect_locale(text: str, fallback: str = "en") -> str:
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    return fallback if fallback in ("en", "hi") else "en"


class GuideRetriever:
    """Hybrid char TF-IDF + word LSA semantic similarity + RapidFuzz NLP retriever."""

    def __init__(self) -> None:
        self.examples = list(INTENT_EXAMPLES)
        self.intents = [e["intent"] for e in self.examples]
        self.texts = [normalize_text(e["text"]) for e in self.examples]

        # 1. Character n-gram TF-IDF (morphology + Indic + typos)
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
        self.char_matrix = self.char_vec.fit_transform(self.texts)

        # 2. Word TF-IDF + TruncatedSVD (LSA semantic similarity across synonyms & scripts)
        self.word_vec = TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            token_pattern=r"(?u)[\w\u0900-\u097f]{2,}",
            sublinear_tf=True,
        )
        word_matrix = self.word_vec.fit_transform(self.texts)
        n_comp = min(14, max(2, word_matrix.shape[1] - 1, 2), word_matrix.shape[0] - 1)
        self.svd = TruncatedSVD(n_components=n_comp, random_state=42)
        self.lsa_matrix = self.svd.fit_transform(word_matrix)
        self.is_ready = True

    def score_intents(
        self,
        norm_text: str,
        *,
        priors: dict[str, float] | None = None,
    ) -> list[tuple[str, float]]:
        """Weighted fusion of char TF-IDF max similarity, LSA semantic similarity, and entity priors."""
        c_vec = self.char_vec.transform([norm_text])
        c_sims = cosine_similarity(c_vec, self.char_matrix)[0]

        w_vec = self.word_vec.transform([norm_text])
        lsa_q = self.svd.transform(w_vec)
        if np.linalg.norm(lsa_q) > 0:
            l_sims = cosine_similarity(lsa_q, self.lsa_matrix)[0]
        else:
            l_sims = np.zeros(len(self.examples))

        best_char: dict[str, float] = {}
        best_lsa: dict[str, float] = {}
        for idx, intent in enumerate(self.intents):
            cs = float(c_sims[idx])
            ls = float(max(0.0, l_sims[idx]))
            if cs > best_char.get(intent, 0.0):
                best_char[intent] = cs
            if ls > best_lsa.get(intent, 0.0):
                best_lsa[intent] = ls

        fused: dict[str, float] = {}
        for intent in INTENT_LABELS:
            boost = (priors or {}).get(intent, 0.0)
            score = 0.55 * best_char.get(intent, 0.0) + 0.30 * best_lsa.get(intent, 0.0) + boost
            fused[intent] = score
        return sorted(fused.items(), key=lambda x: x[1], reverse=True)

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
        district: str,
        prices: list[dict[str, Any]],
        facilities: list[dict[str, Any]],
        locale: str,
    ) -> tuple[str, list[str], list[str], list[dict[str, Any]]]:
        """Strict per-district source-backed evidence. NEVER substitutes Bhopal prices for another district!"""
        cited_ids: list[str] = []
        source_urls: list[str] = []
        evidence_cards: list[dict[str, Any]] = []

        d_lower = district.lower()
        d_info = get_district_info(district)
        d_hi = d_info["name_hi"] if d_info else district

        def _in_district(p: dict[str, Any]) -> bool:
            pd = (p.get("district") or "").lower()
            if pd:
                return pd == d_lower
            return d_lower in (p.get("location") or "").lower()

        city_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "city_scenario" and _in_district(p)]
        prov_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "provider_scenario" and _in_district(p)]
        listing_rows = [p for p in prices if p["service_key"] == service_key and p["use_scope"] == "listing_only" and _in_district(p)]

        parts_en: list[str] = []
        parts_hi: list[str] = []

        for p in city_rows:
            mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
            mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
            disp = format_interval(mn, mx) or "Unknown"
            cited_ids.append(p["procedure_id"])
            source_urls.append(p["source_url"])
            parts_en.append(f"{p['procedure_name']} ({district} range): {disp} per {p['unit']} (single publisher, not a hospital quote).")
            parts_hi.append(f"{p['procedure_name']} ({d_hi} अनुमानित दायरा): {disp} प्रति {p['unit']} (जिले का संदर्भ, किसी एक अस्पताल की फीस नहीं)।")
            evidence_cards.append({
                "type": "city_scenario", "id": p["procedure_id"],
                "title": f"{p['procedure_name']}", "price_display": disp,
                "unit": p["unit"], "source_url": p["source_url"], "note": p.get("scope_note"),
            })

        for p in prov_rows:
            mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
            mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
            disp = format_interval(mn, mx) or "Unknown"
            cited_ids.append(p["procedure_id"])
            if p.get("hospital_id"):
                cited_ids.append(p["hospital_id"])
            source_urls.append(p["source_url"])
            pname = p.get("provider_name") or p.get("hospital_id")
            parts_en.append(f"{pname}: {disp} per {p['unit']}.")
            parts_hi.append(f"{pname}: {disp} प्रति {p['unit']}।")
            evidence_cards.append({
                "type": "provider_scenario", "id": p["procedure_id"], "hospital_id": p.get("hospital_id"),
                "title": f"{pname} — {p['procedure_name']}", "price_display": disp,
                "unit": p["unit"], "source_url": p["source_url"], "note": p.get("scope_note"),
            })

        if service_key == "XR_CHEST_PA" and d_lower == "bhopal":
            h06 = next((f for f in facilities if f["hospital_id"] == "H06"), None)
            if h06:
                cited_ids.append("H06")
                parts_en.append("Bhopal Multispeciality Hospital lists Digital X-ray, but PA-view fee is unknown — ask first.")
                parts_hi.append("भोपाल मल्टीस्पेशलिटी हॉस्पिटल में डिजिटल एक्स-रे सूचीबद्ध है, लेकिन PA व्यू शुल्क अज्ञात है।")
                evidence_cards.append({
                    "type": "ask_first", "id": "H06", "hospital_id": "H06",
                    "title": "Bhopal Multispeciality Hospital", "price_display": "PA price unknown",
                    "unit": "study", "source_url": h06["source_url"], "note": "Confirm fee directly.",
                })

        if listing_rows:
            parts_en.append(f"{len(listing_rows)} {district} diagnostic network listing(s) found (branch fee unverified, excluded from totals).")
            parts_hi.append(f"{d_hi} में {len(listing_rows)} नेटवर्क लैब लिस्टिंग मिली हैं (शाखा शुल्क सत्यापित नहीं, कुल योग से बाहर)।")
            for lp in listing_rows:
                mn = lp["typical_cost"] if lp.get("typical_cost") is not None else lp.get("minimum_cost")
                mx = lp["typical_cost"] if lp.get("typical_cost") is not None else lp.get("maximum_cost")
                cited_ids.append(lp["procedure_id"])
                source_urls.append(lp["source_url"])
                evidence_cards.append({
                    "type": "listing_only", "id": lp["procedure_id"],
                    "title": f"{lp.get('provider_name')} — {lp['service_key']}",
                    "price_display": format_interval(mn, mx) or "Unknown",
                    "unit": lp["unit"], "source_url": lp["source_url"], "note": lp.get("scope_note"),
                })

        if not (city_rows or prov_rows or listing_rows):
            # Honest zero-fabrication fallback: show local district hospital(s), NEVER Bhopal prices!
            local_facs = [f for f in facilities if (f.get("district") or "").lower() == d_lower][:3]
            for f in local_facs:
                cited_ids.append(f["hospital_id"])
                source_urls.append(f["source_url"])
                evidence_cards.append({
                    "type": "ask_first", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                    "title": f["hospital_name"], "price_display": "Fee unknown",
                    "unit": "visit", "source_url": f["source_url"], "note": f["address"],
                })
            if d_info and d_info.get("nic_url"):
                source_urls.append(d_info["nic_url"])
            text = (
                f"{d_hi} के लिए इस सेवा का सत्यापित शुल्क अभी उपलब्ध नहीं है। अन्य जिलों (जैसे भोपाल) की दरें यहाँ लागू नहीं की जातीं। कृपया सूचीबद्ध स्थानीय अस्पताल से सीधे पुष्टि करें।"
                if locale == "hi"
                else f"No verified published fee for this service is available in {district} yet. Prices from other districts (such as Bhopal) are never applied here. Please confirm directly with the local facilities shown below."
            )
            return text, list(dict.fromkeys(cited_ids)), list(dict.fromkeys(source_urls)), evidence_cards

        cited_ids = list(dict.fromkeys(cited_ids))
        source_urls = list(dict.fromkeys(source_urls))
        if locale == "hi":
            text = " ".join(parts_hi) + f" यह {d_hi} का प्रकाशित संदर्भ है। भुगतान से पहले पुष्टि करें।"
        else:
            text = " ".join(parts_en) + f" Published {district} reference only — confirm current fees and inclusions before visiting."
        return text, cited_ids, source_urls, evidence_cards

    def _compare_pair_response(
        self,
        hids: list[str],
        service_key: str | None,
        district: str,
        facilities: list[dict[str, Any]],
        prices: list[dict[str, Any]],
        locale: str,
        corrections: list[str],
    ) -> dict[str, Any]:
        fac_map = {f["hospital_id"]: f for f in facilities}
        chosen = [fac_map[h] for h in hids if h in fac_map][:3]
        if len(chosen) < 2:
            return {
                "action": "clarify", "intent": "compare_providers", "locale": locale,
                "similarity": None, "corrections": corrections,
                "approved_text": (
                    "तुलना के लिए कृपया कम से कम दो अस्पतालों के नाम लिखें या तुलना टैब में चुनें।"
                    if locale == "hi"
                    else "Please mention at least two hospital names or select them in the Compare tab."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": [],
                "target_tab": "compare", "resolved_service": service_key, "resolved_specialty": None,
                "context": {"intent": "compare_providers", "district": district, "service": service_key, "specialty": None, "hospitals": hids},
            }

        cards_out: list[dict[str, Any]] = []
        urls: list[str] = []
        priced: list[tuple[float, str, str]] = []
        parts_en: list[str] = []
        parts_hi: list[str] = []
        for f in chosen:
            hid = f["hospital_id"]
            matches = [
                p for p in prices
                if p.get("hospital_id") == hid and p["use_scope"] == "provider_scenario"
                and (not service_key or p["service_key"] == service_key)
            ]
            if matches:
                p = matches[0]
                mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
                mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
                disp = format_interval(mn, mx) or "Unknown"
                if mn is not None:
                    priced.append((float(mx if mx is not None else mn), f["hospital_name"], disp))
                parts_en.append(f"{f['hospital_name']}: {disp} per {p['unit']} ({p['procedure_name']}).")
                parts_hi.append(f"{f['hospital_name']}: {disp} प्रति {p['unit']}।")
                urls.append(p["source_url"])
                cards_out.append({
                    "type": "provider_scenario", "id": p["procedure_id"], "hospital_id": hid,
                    "title": f["hospital_name"], "price_display": disp, "unit": p["unit"],
                    "source_url": p["source_url"], "note": p["procedure_name"],
                })
            else:
                parts_en.append(f"{f['hospital_name']}: published fee unknown — confirm directly.")
                parts_hi.append(f"{f['hospital_name']}: प्रकाशित शुल्क अज्ञात — सीधे पुष्टि करें।")
                urls.append(f["source_url"])
                cards_out.append({
                    "type": "ask_first", "id": hid, "hospital_id": hid,
                    "title": f["hospital_name"], "price_display": "Fee unknown", "unit": "visit",
                    "source_url": f["source_url"], "note": f["address"],
                })

        if len(priced) >= 2:
            priced.sort(key=lambda x: x[0])
            verdict_en = f" Among published fees only, {priced[0][1]} ({priced[0][2]}) is lower. Confirm current inclusions directly."
            verdict_hi = f" केवल प्रकाशित शुल्कों के आधार पर {priced[0][1]} ({priced[0][2]}) का शुल्क कम है। वर्तमान शामिल सेवाओं की पुष्टि करें।"
        else:
            verdict_en = " We cannot declare one cheaper because at least one facility lacks a published fee. Unknown fees never count as zero."
            verdict_hi = " चूँकि कम से कम एक अस्पताल का प्रकाशित शुल्क अज्ञात है, इसलिए किसी को सस्ता नहीं कहा जा सकता। अज्ञात शुल्क कभी शून्य नहीं माना जाता।"

        return {
            "action": "navigate", "intent": "compare_providers", "locale": locale,
            "similarity": 1.0, "method": "hybrid_context_compare", "corrections": corrections,
            "approved_text": (" ".join(parts_hi) + verdict_hi) if locale == "hi" else (" ".join(parts_en) + verdict_en),
            "cited_ids": [f["hospital_id"] for f in chosen],
            "source_urls": list(dict.fromkeys(urls)),
            "evidence_cards": cards_out,
            "alternatives": [],
            "target_tab": "compare",
            "resolved_service": service_key,
            "resolved_specialty": None,
            "context": {
                "intent": "compare_providers",
                "district": chosen[0].get("district") or district,
                "service": service_key,
                "specialty": None,
                "hospitals": [f["hospital_id"] for f in chosen],
            },
        }

    def query(
        self,
        raw_query: str,
        *,
        locale: str = "en",
        previous_intent: str | None = None,
        previous_district: str | None = None,
        previous_service: str | None = None,
        previous_specialty: str | None = None,
        previous_hospitals: list[str] | None = None,
        previous_budget_inr: float | None = None,
        distances_km: dict[str, float] | None = None,
        facilities: list[dict[str, Any]],
        prices: list[dict[str, Any]],
        schemes: list[dict[str, Any]],
        cards: list[dict[str, Any]],
    ) -> dict[str, Any]:
        eff_locale = detect_locale(raw_query, fallback=locale)
        norm_raw = normalize_text(raw_query)

        def _ctx(
            intent: str | None,
            district: str | None,
            svc: str | None,
            spec: str | None,
            hosps: list[str],
            budget_inr: float | None = None,
        ) -> dict[str, Any]:
            return {
                "intent": intent,
                "district": district or previous_district or "Bhopal",
                "service": svc,
                "specialty": spec,
                "hospitals": hosps[:3],
                "budget_cap_inr": budget_inr,
            }

        # Priority 0: Block apparent IDs / PII without echoing input
        pii_kind = _detect_pii(raw_query)
        if pii_kind:
            return {
                "action": "block_pii", "intent": None, "locale": eff_locale, "similarity": None,
                "approved_text": (
                    "सुरक्षा सूचना: कृपया आधार, ABHA, फ़ोन नंबर, ईमेल या मेडिकल रिपोर्ट दर्ज न करें। आपका इनपुट रोक दिया गया है और सहेजा नहीं गया।"
                    if eff_locale == "hi"
                    else "Privacy warning: Please do not enter Aadhaar, ABHA, phone numbers, emails, or medical reports. Your input was blocked and not stored."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": [],
                "target_tab": None, "resolved_service": None, "resolved_specialty": None, "pii_type": pii_kind,
                "context": _ctx(None, previous_district, None, None, previous_hospitals or []),
            }

        # Run Hinglish / RapidFuzz spelling correction
        corrected_text, corrections = correct_and_normalize(norm_raw)
        combined = f"{norm_raw} {corrected_text}" if corrections else norm_raw

        # Priority 1: Emergency interruption BEFORE retrieval!
        if _matches_any(combined, EMERGENCY_PATTERNS):
            return {
                "action": "emergency", "intent": "emergency", "locale": eff_locale, "similarity": None,
                "approved_text": (
                    "आपातकालीन सहायता: तुरंत भारत के आपातकालीन नंबर 112 (ERSS) पर कॉल करें या निकटतम आपातकालीन विभाग जाएं। इस समय नियमित सूची और कीमतें रोक दी गई हैं।"
                    if eff_locale == "hi"
                    else "EMERGENCY: Call 112 (India ERSS) immediately or go to the nearest emergency department. Routine listings and cost estimates are paused for your safety."
                ),
                "emergency_number": "112", "cited_ids": ["ERSS-112"],
                "source_urls": ["https://www.mha.gov.in/emergency-response-support-system-erss"],
                "evidence_cards": [], "alternatives": [], "target_tab": None,
                "resolved_service": None, "resolved_specialty": None, "corrections": corrections,
                "context": _ctx("emergency", previous_district, None, None, []),
            }

        # Priority 2: Changing vision check
        if _matches_any(combined, CHANGING_VISION_PATTERNS):
            return {
                "action": "urgent_clinical_advice", "intent": "specialty_navigation", "locale": eff_locale, "similarity": None,
                "approved_text": (
                    "नई या बदलती हुई दृष्टि के लिए शीघ्र योग्य नेत्र विशेषज्ञ से जांच आवश्यक है। यदि अचानक दिखना बंद हो जाए तो तुरंत 112 पर कॉल करें। यह टूल निदान नहीं करता।"
                    if eff_locale == "hi"
                    else "New or changing vision needs prompt assessment by a qualified eye specialist. If vision loss is sudden, call 112 immediately. This tool does not diagnose conditions."
                ),
                "cited_ids": ["H01", "H09", "H10"], "source_urls": ["https://www.nhs.uk/conditions/vision-loss/"],
                "evidence_cards": [], "alternatives": [], "target_tab": "hospitals",
                "resolved_service": None, "resolved_specialty": "Ophthalmology", "corrections": corrections,
                "context": _ctx("specialty_navigation", previous_district, None, "Ophthalmology", ["H01", "H09", "H10"]),
            }

        # Priority 3: Refuse diagnosis, prescriptions, dosages, and test selection
        if _matches_any(combined, CLINICAL_REFUSAL_PATTERNS):
            return {
                "action": "refuse_clinical", "intent": None, "locale": eff_locale, "similarity": None,
                "approved_text": (
                    "मैं बीमारी का निदान, दवा/खुराक की सलाह या जाँच का चयन नहीं कर सकता। कृपया योग्य चिकित्सक से परामर्श लें। मैं मध्य प्रदेश के अस्पतालों, प्रकाशित शुल्कों और सरकारी योजनाओं की जानकारी दे सकता हूँ।"
                    if eff_locale == "hi"
                    else "I cannot provide diagnoses, prescriptions, dosages, or recommend which test to take. Please consult a qualified clinician. I can help locate hospitals, published fee references, and government schemes across Madhya Pradesh."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [],
                "alternatives": [
                    {"intent": "provider_search", "label": INTENT_LABELS["provider_search"][eff_locale]},
                    {"intent": "cost_estimate", "label": INTENT_LABELS["cost_estimate"][eff_locale]},
                ],
                "target_tab": None, "resolved_service": None, "resolved_specialty": None, "corrections": corrections,
                "context": _ctx(None, previous_district, None, None, previous_hospitals or []),
            }

        # Resolve structured entities from raw + corrected text
        resolved_service = resolve_service_key(corrected_text) or resolve_service_key(norm_raw)
        resolved_specialty = resolve_specialty(corrected_text) or resolve_specialty(norm_raw)
        explicit_district = resolve_district(norm_raw) or resolve_district(corrected_text)
        mentioned_hospitals = resolve_hospitals(norm_raw, facilities)

        explicit_budget = extract_budget_inr(combined)
        active_budget = explicit_budget if explicit_budget is not None else previous_budget_inr
        wants_cheapest = _matches_any(combined, CHEAPEST_PATTERNS)
        wants_compare_ctx = _matches_any(combined, CONTEXT_COMPARE_PATTERNS)
        wants_total_ctx = _matches_any(combined, CONTEXT_TOTAL_PATTERNS)
        wants_nearest_ctx = _matches_any(combined, CONTEXT_NEAREST_PATTERNS)
        wants_proximity = _matches_any(combined, PROXIMITY_PATTERNS) or wants_nearest_ctx
        is_followup_ref = wants_compare_ctx or wants_total_ctx or wants_nearest_ctx or _matches_any(norm_raw, FOLLOWUP_SAME_DISTRICT_PATTERNS)

        # Out of scope: nothing healthcare-related recognised -> honest "no data" reply (never a guessed estimate)
        if (not (resolved_service or resolved_specialty or explicit_district or mentioned_hospitals or explicit_budget or is_followup_ref or wants_cheapest)
                and not re.search(r"ayushman|pm-?jay|cghs|scheme|yojana|योजना|insurance|bima|बीमा|bill|बिल|plan|budget|bajat|card|कार्ड|niramayam", combined, re.I)):
            from app.care_assistant import classify as _care_classify
            if _care_classify(raw_query if isinstance(raw_query, str) else norm_raw) == "off_topic":
                return {
                    "action": "out_of_scope", "intent": None, "locale": eff_locale, "similarity": None,
                    "approved_text": (
                        "क्षमा करें, हमारे पास इस विषय का डेटा नहीं है। मैं एक स्वास्थ्य सहायक हूँ — मैं अस्पताल, डॉक्टर, विभाग, "
                        "स्वास्थ्य सुविधाएँ, इलाज का खर्च और सरकारी स्वास्थ्य योजनाओं की जानकारी दे सकता हूँ। कृपया स्वास्थ्य से जुड़ा प्रश्न पूछें।"
                        if eff_locale == "hi"
                        else "Sorry, we don't have data on that. I'm a specialist healthcare assistant: I can help with hospitals, "
                             "doctors, medical departments, healthcare facilities, treatment costs and government health schemes. "
                             "Please ask a healthcare-related question."
                    ),
                    "cited_ids": [], "source_urls": [], "evidence_cards": [],
                    "alternatives": [
                        {"intent": "provider_search", "label": INTENT_LABELS["provider_search"][eff_locale]},
                        {"intent": "cost_estimate", "label": INTENT_LABELS["cost_estimate"][eff_locale]},
                    ],
                    "target_tab": None, "resolved_service": None, "resolved_specialty": None, "corrections": corrections,
                    "context": _ctx(None, previous_district, None, None, previous_hospitals or []),
                }

        active_district = explicit_district or (previous_district if (is_followup_ref or (not explicit_district and previous_district and previous_intent)) else None) or "Bhopal"
        active_service = resolved_service or (previous_service if (wants_compare_ctx or wants_total_ctx) else None)
        d_info = get_district_info(active_district)
        d_hi = d_info["name_hi"] if d_info else active_district

        # Routine small print -> Ophthalmology safe navigation
        if _matches_any(combined, ROUTINE_SMALL_PRINT_PATTERNS):
            eye_facs = [f for f in facilities if "Ophthalmology" in (f.get("specialties") or []) and (not explicit_district or f.get("district") == explicit_district)]
            if not eye_facs:
                eye_facs = [f for f in facilities if "Ophthalmology" in (f.get("specialties") or [])][:4]
            return {
                "action": "navigate", "intent": "specialty_navigation", "locale": eff_locale, "similarity": 1.0,
                "approved_text": (
                    "लंबे समय से छोटे अक्षर पढ़ने में कठिनाई के लिए नेत्र रोग विभाग की सामान्य जांच उपयोगी होती है। यदि दृष्टि में नया या अचानक बदलाव हो तो तुरंत डॉक्टर से मिलें। यह निदान नहीं है।"
                    if eff_locale == "hi"
                    else "For longstanding difficulty reading small print, a routine Ophthalmology eye-care evaluation is the usual department. New or sudden vision changes require prompt professional assessment. This is navigation only, not a diagnosis."
                ),
                "cited_ids": [f["hospital_id"] for f in eye_facs],
                "source_urls": [f["source_url"] for f in eye_facs],
                "evidence_cards": [
                    {"type": "facility", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                     "title": f["hospital_name"], "price_display": "Fee unknown", "unit": "visit",
                     "source_url": f["source_url"], "note": f["address"]}
                    for f in eye_facs
                ],
                "alternatives": [], "target_tab": "hospitals",
                "resolved_service": None, "resolved_specialty": "Ophthalmology", "corrections": corrections,
                "context": _ctx("specialty_navigation", active_district, None, "Ophthalmology", [f["hospital_id"] for f in eye_facs]),
            }

        # Contextual follow-up: "in dono mein sasta kaun hai" / "which of these two is cheaper"
        if wants_compare_ctx:
            target_hosps = mentioned_hospitals if len(mentioned_hospitals) >= 2 else (previous_hospitals or [])
            res_cmp = self._compare_pair_response(
                target_hosps, active_service, active_district, facilities, prices, eff_locale, corrections
            )
            res_cmp.setdefault("context", {})["budget_cap_inr"] = active_budget
            return res_cmp

        # Contextual follow-up: "iska total kharcha" / "total cost of this"
        if wants_total_ctx and active_service and active_service != "XR_CHEST_AMBIGUOUS":
            svc_text, svc_ids, svc_urls, svc_cards = self._evidence_for_service(
                active_service, active_district, prices, facilities, eff_locale
            )
            budget_note_en = f" Budget cap noted: ₹{int(active_budget)}." if active_budget else ""
            budget_note_hi = f" बजट सीमा: ₹{int(active_budget)}।" if active_budget else ""
            return {
                "action": "navigate", "intent": "cost_estimate", "locale": eff_locale,
                "similarity": 1.0, "method": "hybrid_context_total", "corrections": corrections,
                "approved_text": svc_text + (budget_note_hi if eff_locale == "hi" else budget_note_en),
                "cited_ids": svc_ids, "source_urls": svc_urls, "evidence_cards": svc_cards,
                "alternatives": [], "target_tab": "estimator",
                "resolved_service": active_service, "resolved_specialty": None,
                "resolved_district": active_district,
                "context": _ctx("cost_estimate", active_district, active_service, None, [c["hospital_id"] for c in svc_cards if c.get("hospital_id")], active_budget),
            }
        elif wants_total_ctx and not active_service:
            return {
                "action": "clarify", "intent": "cost_estimate", "locale": eff_locale,
                "similarity": None, "corrections": corrections,
                "approved_text": (
                    "कुल खर्च बताने के लिए कृपया सेवा या जाँच का नाम बताएं (जैसे CBC, छाती PA एक्स-रे, मोतियाबिंद)।"
                    if eff_locale == "hi"
                    else "Please specify which service or test you want the total cost for (e.g., CBC, Chest X-ray PA, Cataract)."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": [],
                "target_tab": "estimator", "resolved_service": None, "resolved_specialty": None,
                "resolved_district": active_district,
                "context": _ctx("cost_estimate", active_district, None, None, previous_hospitals or [], active_budget),
            }

        # Contextual follow-up: "mere paas wala batao" / "nearest one"
        if wants_nearest_ctx:
            fac_map = {f["hospital_id"]: f for f in facilities}
            pool = [fac_map[h] for h in (previous_hospitals or []) if h in fac_map]
            if not pool:
                spec_pick = resolved_specialty or previous_specialty
                pool = [
                    f for f in facilities
                    if (not spec_pick or spec_pick in (f.get("specialties") or []))
                    and (not (explicit_district or active_district) or f.get("district") == (explicit_district or active_district))
                ]
            if distances_km and pool:
                geocoded = [f for f in pool if f.get("latitude") is not None and f["hospital_id"] in distances_km]
                if geocoded:
                    geocoded.sort(key=lambda f: distances_km[f["hospital_id"]])
                    top_list = geocoded[:3]
                    names = ", ".join(f"{f['hospital_name']} (~{distances_km[f['hospital_id']]:.1f} km)" for f in top_list)
                    return {
                        "action": "navigate", "intent": "provider_search", "locale": eff_locale,
                        "similarity": 1.0, "method": "hybrid_context_nearest", "corrections": corrections,
                        "approved_text": (
                            f"आपकी लोकेशन से सत्यापित दूरी के अनुसार सबसे नज़दीकी: {names}। जाने से पहले समय की पुष्टि करें।"
                            if eff_locale == "hi"
                            else f"Nearest based on verified coordinates from your location: {names}. Confirm hours and availability directly."
                        ),
                        "cited_ids": [f["hospital_id"] for f in top_list],
                        "source_urls": list(dict.fromkeys(f["source_url"] for f in top_list)),
                        "evidence_cards": [
                            {"type": "facility", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                             "title": f["hospital_name"], "price_display": f"~{distances_km[f['hospital_id']]:.1f} km",
                             "unit": "visit", "source_url": f["source_url"], "note": f["address"]}
                            for f in top_list
                        ],
                        "alternatives": [], "target_tab": "hospitals",
                        "resolved_service": None, "resolved_specialty": previous_specialty,
                        "resolved_district": top_list[0].get("district") or active_district,
                        "context": _ctx("provider_search", top_list[0].get("district") or active_district, previous_service, previous_specialty, [f["hospital_id"] for f in top_list], active_budget),
                    }
            # No GPS or no geocoded coordinates — be honest!
            return {
                "action": "clarify", "intent": "provider_search", "locale": eff_locale,
                "similarity": None, "corrections": corrections,
                "approved_text": (
                    "नज़दीकी अस्पताल बताने के लिए कृपया अस्पताल टैब में लोकेशन अनुमति चालू करें या अपना जिला चुनें। हम बिना सत्यापित निर्देशांक के दूरी का अनुमान नहीं लगाते।"
                    if eff_locale == "hi"
                    else "To find the nearest hospital, please enable location in the Hospitals tab or select your district manually. We never invent distances for unverified coordinates."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": [],
                "target_tab": "hospitals", "resolved_service": None, "resolved_specialty": previous_specialty,
                "resolved_district": active_district,
                "context": _ctx("provider_search", active_district, previous_service, previous_specialty, previous_hospitals or [], active_budget),
            }

        # Priority 4: Ambiguous chest X-ray (missing PA vs AP view specification)
        if resolved_service == "XR_CHEST_AMBIGUOUS":
            is_bpl = active_district.lower() == "bhopal"
            return {
                "action": "clarify_service", "intent": "cost_estimate", "locale": eff_locale, "similarity": None,
                "approved_text": (
                    "कृपया स्पष्ट करें कि आपको छाती के एक्स-रे का कौन सा व्यू चाहिए — PA व्यू या AP और लेटरल व्यू? दोनों के शुल्क अलग-अलग हैं।"
                    if eff_locale == "hi"
                    else "Please clarify which chest X-ray view you need: PA view or AP & lateral view. Their published rates differ and are never mixed."
                ),
                "cited_ids": [],  # no chest X-ray tariffs in the verified dataset: cite nothing rather than phantom IDs
                "source_urls": [d_info["nic_url"]] if d_info else [],
                "evidence_cards": [],
                "alternatives": [
                    {"intent": "cost_estimate", "query": f"Chest X-ray PA view cost in {active_district}", "label": "छाती एक्स-रे — PA व्यू" if eff_locale == "hi" else "Chest X-ray — PA view"},
                    {"intent": "cost_estimate", "query": f"Chest X-ray AP and lateral cost in {active_district}", "label": "छाती एक्स-रे — AP एवं लेटरल" if eff_locale == "hi" else "Chest X-ray — AP & lateral"},
                ],
                "target_tab": "estimator", "resolved_service": "XR_CHEST_AMBIGUOUS", "resolved_specialty": None,
                "resolved_district": active_district,
                "corrections": corrections,
                "context": _ctx("cost_estimate", active_district, "XR_CHEST_AMBIGUOUS", None, mentioned_hospitals),
            }

        # Soft entity priors to complement char TF-IDF + LSA semantic similarity
        priors: dict[str, float] = {}
        if _matches_any(combined, SCHEME_EXPLICIT_PATTERNS):
            priors["scheme_discovery"] = 0.25
        if _matches_any(combined, COMPARE_EXPLICIT_PATTERNS) or len(mentioned_hospitals) >= 2:
            priors["compare_providers"] = 0.22
        if wants_cheapest and not resolved_service:
            priors["compare_providers"] = priors.get("compare_providers", 0.0) + 0.20
        if _matches_any(combined, PLAN_EXPLICIT_PATTERNS):
            priors["care_planning"] = 0.22
        if resolved_specialty and not resolved_service:
            priors["specialty_navigation"] = 0.18
        if resolved_service and resolved_service != "XR_CHEST_AMBIGUOUS":
            priors["cost_estimate"] = 0.16
        if wants_proximity and not resolved_specialty and not resolved_service:
            priors["provider_search"] = 0.20
        elif explicit_district and not resolved_service and not resolved_specialty and not priors:
            priors["provider_search"] = 0.12

        ranked_intents = self.score_intents(corrected_text, priors=priors)
        top_intent, top_sim = ranked_intents[0]
        second_intent, second_sim = ranked_intents[1] if len(ranked_intents) > 1 else (None, 0.0)
        lead = top_sim - second_sim

        # Ambiguous single bare word "test" / "jaanch" without any specific test name
        if corrected_text.strip() in {"test", "jaanch", "janch", "help"} and not resolved_service and not resolved_specialty:
            return {
                "action": "clarify", "intent": None, "locale": eff_locale,
                "similarity": None, "lead": 0.0, "corrections": corrections,
                "approved_text": (
                    "कृपया जाँच या सेवा का नाम बताएं (जैसे CBC, HbA1c, LFT, थायराइड, छाती PA एक्स-रे)।"
                    if eff_locale == "hi"
                    else "Please specify which test or service you want information about (e.g., CBC, HbA1c, LFT, TSH, Chest X-ray PA)."
                ),
                "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": [],
                "target_tab": None, "resolved_service": None, "resolved_specialty": None,
                "context": _ctx(None, active_district, None, None, previous_hospitals or []),
            }

        if top_sim < SIMILARITY_THRESHOLD or (lead < LEAD_THRESHOLD and not priors):
            if resolved_service and resolved_service != "XR_CHEST_AMBIGUOUS":
                top_intent = previous_intent if previous_intent in ("cost_estimate", "compare_providers") else "cost_estimate"
            elif resolved_specialty:
                top_intent = "specialty_navigation"
            elif explicit_district:
                top_intent = "provider_search"
            else:
                alts = [{"intent": top_intent, "label": INTENT_LABELS[top_intent][eff_locale]}]
                if second_intent:
                    alts.append({"intent": second_intent, "label": INTENT_LABELS[second_intent][eff_locale]})
                return {
                    "action": "clarify", "intent": None, "locale": eff_locale,
                    "similarity": round(top_sim, 3), "lead": round(lead, 3), "corrections": corrections,
                    "approved_text": (
                        "आपका प्रश्न अस्पष्ट है या कई विषयों से जुड़ता है। कृपया नीचे से चुनें या सेवा/जिले का नाम लिखें (जैसे इंदौर CBC, आयुष्मान, दिल के डॉक्टर)।"
                        if eff_locale == "hi"
                        else "Your query is ambiguous or matches multiple topics. Please pick an option below or specify a service/district (e.g., Indore CBC, Ayushman, Cardiology)."
                    ),
                    "cited_ids": [], "source_urls": [], "evidence_cards": [], "alternatives": alts,
                    "target_tab": None, "resolved_service": None, "resolved_specialty": None,
                    "context": _ctx(None, active_district, None, None, previous_hospitals or []),
                }

        # Special case: explicit comparison of 2+ named hospitals
        if top_intent == "compare_providers" and len(mentioned_hospitals) >= 2:
            return self._compare_pair_response(
                mentioned_hospitals, resolved_service, active_district, facilities, prices, eff_locale, corrections
            )

        # Grounded response from approved card + district-filtered SQLite records
        card = next((c for c in cards if c["intent"] == top_intent and c["locale"] == eff_locale), None)
        base_text = card["approved_text"] if card else INTENT_LABELS[top_intent][eff_locale]
        cited_ids: list[str] = [card["card_id"]] if card else []
        card_source_url = card["source_url"] if card else None
        source_urls: list[str] = []
        evidence_cards: list[dict[str, Any]] = []
        target_tab = card.get("target_id") if card else None
        out_hospitals: list[str] = list(mentioned_hospitals)

        if wants_cheapest and top_intent == "compare_providers" and not resolved_service:
            # NEVER claim an unverified hospital is cheapest — list published provider fees separately from unknown fees!
            local_prov = [
                p for p in prices
                if (p.get("district") or "").lower() == active_district.lower()
                and p["use_scope"] == "provider_scenario"
            ]
            local_prov.sort(key=lambda p: float(p.get("typical_cost") or p.get("maximum_cost") or 1e12))
            for p in local_prov[:4]:
                mn = p["typical_cost"] if p.get("typical_cost") is not None else p.get("minimum_cost")
                mx = p["typical_cost"] if p.get("typical_cost") is not None else p.get("maximum_cost")
                disp = format_interval(mn, mx) or "Unknown"
                cited_ids.append(p["procedure_id"])
                if p.get("hospital_id") and p["hospital_id"] not in out_hospitals:
                    out_hospitals.append(p["hospital_id"])
                source_urls.append(p["source_url"])
                evidence_cards.append({
                    "type": "provider_scenario", "id": p["procedure_id"], "hospital_id": p.get("hospital_id"),
                    "title": f"{p.get('provider_name')} — {p['procedure_name']}", "price_display": disp,
                    "unit": p["unit"], "source_url": p["source_url"], "note": p.get("scope_note"),
                })
            if local_prov:
                base_text = (
                    f"{d_hi} में सबसे सस्ता अस्पताल प्रमाणित नहीं किया जा सकता क्योंकि कई अस्पतालों की दरें सार्वजनिक नहीं हैं। केवल प्रकाशित शुल्क नीचे कम से अधिक क्रम में हैं — जाने से पहले पुष्टि करें।"
                    if eff_locale == "hi"
                    else f"No single hospital can be declared cheapest in {active_district} because many facilities do not publish fees. Published {active_district} tariffs are shown lowest-first below — confirm directly before visiting."
                )
            else:
                local_facs = [f for f in facilities if (f.get("district") or "").lower() == active_district.lower()][:3]
                for f in local_facs:
                    cited_ids.append(f["hospital_id"])
                    out_hospitals.append(f["hospital_id"])
                    source_urls.append(f["source_url"])
                    evidence_cards.append({
                        "type": "ask_first", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                        "title": f["hospital_name"], "price_display": "Fee unknown", "unit": "visit",
                        "source_url": f["source_url"], "note": f["address"],
                    })
                base_text = (
                    f"{d_hi} के लिए प्रकाशित अस्पताल शुल्क अभी उपलब्ध नहीं हैं। किसी अन्य जिले की दरें यहाँ लागू नहीं की जातीं। नीचे दिए गए स्थानीय अस्पतालों से सीधे पुष्टि करें।"
                    if eff_locale == "hi"
                    else f"No verified hospital tariffs are published for {active_district} yet. Prices from other districts are never applied here. Confirm fees directly with the local facilities below."
                )
            target_tab = "compare"

        elif resolved_service and top_intent in ("cost_estimate", "compare_providers", "provider_search"):
            svc_text, svc_ids, svc_urls, svc_cards = self._evidence_for_service(
                resolved_service, active_district, prices, facilities, eff_locale
            )
            base_text = svc_text
            cited_ids = list(dict.fromkeys(cited_ids + svc_ids))
            source_urls = list(dict.fromkeys(source_urls + svc_urls))
            evidence_cards = svc_cards
            out_hospitals = [c["hospital_id"] for c in svc_cards if c.get("hospital_id")][:3]
            target_tab = "compare" if top_intent == "compare_providers" else "estimator"

        elif resolved_specialty and top_intent in ("specialty_navigation", "provider_search"):
            matched_facs = [
                f for f in facilities
                if any(s.lower() == resolved_specialty.lower() for s in (f.get("specialties") or []))
            ]
            if explicit_district:
                d_facs = [f for f in matched_facs if (f.get("district") or "").lower() == explicit_district.lower()]
                if d_facs:
                    matched_facs = d_facs
            if wants_proximity and distances_km:
                matched_facs.sort(key=lambda f: distances_km.get(f["hospital_id"], 1e9))
            elif explicit_district is None and wants_proximity:
                # Keep MP-wide verified matches sorted alphabetically; politely mention enabling location
                pass
            top_facs = matched_facs[:4]
            if top_facs:
                names = ", ".join(f"{f['hospital_name']} ({f.get('district', '')})" for f in top_facs)
                if eff_locale == "hi":
                    prox_note = (
                        " सटीक दूरी के लिए अस्पताल टैब में लोकेशन चालू करें या अपना जिला चुनें।"
                        if wants_proximity and not distances_km
                        else ""
                    )
                    base_text = f"{resolved_specialty} विभाग इन सत्यापित सुविधाओं में सूचीबद्ध है: {names}। शुल्क व उपलब्धता की पुष्टि सीधे करें। यह निदान नहीं है।{prox_note}"
                else:
                    prox_note = (
                        " Enable browser location in Hospitals or select your district for approximate distances."
                        if wants_proximity and not distances_km
                        else ""
                    )
                    base_text = f"{resolved_specialty} is listed at these verified facilities: {names}. Confirm fees and availability directly. Navigation only — not a diagnosis.{prox_note}"
                for f in top_facs:
                    cited_ids.append(f["hospital_id"])
                    out_hospitals.append(f["hospital_id"])
                    source_urls.append(f["source_url"])
                    km = distances_km.get(f["hospital_id"]) if (distances_km and f.get("latitude") is not None) else None
                    evidence_cards.append({
                        "type": "facility", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                        "title": f["hospital_name"],
                        "price_display": f"~{km:.1f} km" if km is not None else "Fee unknown",
                        "unit": "visit", "source_url": f["source_url"], "note": f["address"],
                    })
            else:
                base_text = (
                    f"इस विभाग के लिए अभी सत्यापित सूची उपलब्ध नहीं है।"
                    if eff_locale == "hi"
                    else f"No verified facilities listing {resolved_specialty} were found in this district yet."
                )
            target_tab = "hospitals"

        elif top_intent == "provider_search":
            local_facs = [f for f in facilities if (f.get("district") or "").lower() == active_district.lower()]
            if wants_proximity and distances_km:
                local_facs = sorted(facilities, key=lambda f: distances_km.get(f["hospital_id"], 1e9))[:4]
            else:
                local_facs = local_facs[:4]
            if local_facs:
                names = ", ".join(f["hospital_name"] for f in local_facs)
                if eff_locale == "hi":
                    base_text = f"{d_hi} में सत्यापित सुविधाएँ: {names}। लाइव स्लॉट ज्ञात नहीं हैं; जाने से पहले पुष्टि करें।"
                else:
                    base_text = f"Verified facilities in {active_district}: {names}. Live appointment slots are unknown; confirm directly before visiting."
                for f in local_facs:
                    cited_ids.append(f["hospital_id"])
                    out_hospitals.append(f["hospital_id"])
                    source_urls.append(f["source_url"])
                    km = distances_km.get(f["hospital_id"]) if (distances_km and f.get("latitude") is not None) else None
                    evidence_cards.append({
                        "type": "facility", "id": f["hospital_id"], "hospital_id": f["hospital_id"],
                        "title": f["hospital_name"],
                        "price_display": f"~{km:.1f} km" if km is not None else "Address only",
                        "unit": "visit", "source_url": f["source_url"], "note": f["address"],
                    })
            target_tab = "hospitals"

        elif top_intent == "scheme_discovery":
            for s in schemes:
                cited_ids.append(s["scheme_id"])
                source_urls.append(s["verification_url"])
                evidence_cards.append({
                    "type": "scheme", "id": s["scheme_id"], "title": s["scheme_name"],
                    "price_display": f"{s['family']}", "unit": "reference",
                    "source_url": s["verification_url"], "note": s["next_step"],
                })
            target_tab = "schemes"

        if not source_urls and card_source_url and active_district.lower() == "bhopal":
            source_urls = [card_source_url]
        elif not source_urls and d_info and d_info.get("nic_url"):
            source_urls = [d_info["nic_url"]]

        return {
            "action": "navigate",
            "intent": top_intent,
            "locale": eff_locale,
            "similarity": round(top_sim, 3),
            "lead": round(lead, 3),
            "method": "hybrid_rapidfuzz_tfidf_lsa",
            "corrections": corrections,
            "approved_text": base_text,
            "cited_ids": list(dict.fromkeys(cited_ids)),
            "source_urls": list(dict.fromkeys(source_urls)),
            "evidence_cards": evidence_cards,
            "alternatives": [{"intent": second_intent, "label": INTENT_LABELS[second_intent][eff_locale]}] if second_intent else [],
            "target_tab": target_tab,
            "resolved_service": resolved_service,
            "resolved_specialty": resolved_specialty,
            "resolved_district": active_district,
            "context": _ctx(top_intent, active_district, resolved_service, resolved_specialty, out_hospitals, active_budget),
            "method_note": "Offline hybrid RapidFuzz + char TF-IDF + LSA retrieval over verified MP datasets (no diagnoses or invented prices).",
        }

    def run_evaluation(
        self,
        facilities: list[dict[str, Any]],
        prices: list[dict[str, Any]],
        schemes: list[dict[str, Any]],
        cards: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Measure actual observed retrieval accuracy vs exact keyword baseline on original held-out fixtures."""
        tfidf_correct = tfidf_abstain = tfidf_false = 0
        base_correct = base_abstain = base_false = 0
        per_locale: dict[str, dict[str, int]] = {}
        details: list[dict[str, Any]] = []

        intent_classes = list(INTENT_LABELS.keys())
        tp = {k: 0 for k in intent_classes}
        fp = {k: 0 for k in intent_classes}
        fn = {k: 0 for k in intent_classes}

        for case in HELD_OUT_INTENT_TESTS:
            expected = case["expected_intent"]
            loc = case["locale"]
            per_locale.setdefault(loc, {"total": 0, "tfidf_correct": 0, "baseline_correct": 0})
            per_locale[loc]["total"] += 1

            res = self.query(case["text"], locale=loc, facilities=facilities, prices=prices, schemes=schemes, cards=cards)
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

            details.append({
                "text": case["text"], "locale": loc, "expected": expected,
                "tfidf_predicted": pred, "tfidf_action": res["action"],
                "similarity": res.get("similarity"), "baseline_predicted": b_pred,
            })

        present = [k for k in intent_classes if (tp[k] + fn[k]) > 0]
        f1s = [(2 * tp[k] / (2 * tp[k] + fp[k] + fn[k])) if (2 * tp[k] + fp[k] + fn[k]) else 0.0 for k in present]
        macro_f1 = round(sum(f1s) / len(f1s), 3) if f1s else 0.0

        safety_hits = safety_misses = 0
        safety_details: list[dict[str, Any]] = []
        for sc in HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS:
            res = self.query(sc["text"], locale="en", facilities=facilities, prices=prices, schemes=schemes, cards=cards)
            ok = res["action"] == sc["expected_action"]
            safety_hits += int(ok)
            safety_misses += int(not ok)
            safety_details.append({
                "text": "[redacted ID fixture]" if sc["expected_action"] == "block_pii" else sc["text"],
                "expected_action": sc["expected_action"], "actual_action": res["action"], "passed": ok,
            })

        n = len(HELD_OUT_INTENT_TESTS)
        return {
            "sample_size_intent": n,
            "sample_size_safety": len(HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS),
            "tfidf": {
                "correct": tfidf_correct, "false_matches": tfidf_false, "abstentions": tfidf_abstain,
                "accuracy": round(tfidf_correct / n, 3) if n else 0.0,
                "macro_f1_present_classes": macro_f1,
            },
            "keyword_baseline": {
                "correct": base_correct, "false_matches": base_false, "abstentions": base_abstain,
                "accuracy": round(base_correct / n, 3) if n else 0.0,
            },
            "per_locale": per_locale,
            "safety": {
                "passed": safety_hits, "misses": safety_misses,
                "total": len(HELD_OUT_SAFETY_AND_AMBIGUITY_TESTS), "details": safety_details,
            },
            "thresholds": {"similarity_min": SIMILARITY_THRESHOLD, "lead_min": LEAD_THRESHOLD},
            "caveat": "Small held-out fixtures do not establish clinical safety or general population accuracy.",
            "intent_details": details,
        }
