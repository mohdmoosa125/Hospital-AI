"""Specialist AI healthcare assistant: discovery of hospitals, doctors and facilities.

Pipeline for every message (cheap rules first, no AI delay for emergencies):

1. Emergency detection          → immediate 112 guidance + nearest emergency-capable hospitals
2. Healthcare-only intent filter → fixed refusal for unrelated questions
3. Diagnosis / prescription guard → no diagnosis, no medicines; points to the right specialty
4. Intent: discovery (symptom → specialty, facility, doctor availability, nearby hospital)
           or general health information (RAG over validated documents, with sources)
5. Discovery uses direct database queries over the catalogue + admin overlay
   (departments, doctors, live availability, facilities, GPS) — never vector search.

Nothing is invented: hospitals, doctors, contacts and coordinates come only from the
catalogue (data/HOSPITALS.json) or from hospital administrators.
"""

from __future__ import annotations

import math
import re
from typing import Any

from app.admin_store import AdminStore
from app.mp_districts import infer_district_from_text

DISCLAIMER = (
    "Recommendations are for healthcare discovery only and do not replace professional medical assessment. "
    "Please confirm availability with the hospital before visiting."
)
OFF_TOPIC_REPLY = (
    "Sorry, we don't have data on that. "
    "I'm a specialist healthcare assistant. I can help you discover hospitals, doctors, medical departments, "
    "healthcare facilities, and healthcare information. Your question appears unrelated to healthcare. "
    "Please ask me a healthcare-related question."
)
EMERGENCY_REPLY = (
    "This may be a medical emergency. Call 112 now (India emergency number) or go to the nearest emergency "
    "department immediately. Do not wait for an online answer."
)

# ----------------------------------------------------------------------------- lexicons
# canonical specialty -> (department aliases used to match catalogue/admin records, symptom/keyword triggers)
SPECIALTIES: dict[str, dict[str, list[str]]] = {
    "Orthopaedics": {
        "dept": ["orthopaed", "orthoped", "ortho", "joint replacement", "spine", "trauma"],
        "kw": ["knee", "joint pain", "joints", "back pain", "fracture", "broken bone", "bone", "sprain", "shoulder pain",
               "hip pain", "arthritis", "ligament", "orthopaed", "orthoped", "ortho", "neck pain", "spine", "slip disc",
               "ghutna", "ghutne", "घुटन", "हड्डी", "kamar dard", "जोड़ों"],
    },
    "Cardiology": {
        "dept": ["cardio", "ctvs", "cath lab", "heart"],
        "kw": ["heart", "cardiac", "cardiolog", "palpitation", "blood pressure", "hypertension", "bp ", "high bp",
               "cholesterol", "दिल", "हृदय"],
    },
    "Neurology": {
        "dept": ["neuro"],
        "kw": ["headache", "migraine", "seizure", "epilepsy", "numbness", "neurolog", "nerve", "dizziness", "vertigo",
               "memory loss", "paralysis", "सिरदर्द"],
    },
    "ENT": {
        "dept": ["ent", "otorhino", "ear nose"],
        "kw": ["ear pain", "ear ", "hearing", "nose", "sinus", "throat", "tonsil", "ent ", "कान", "गला"],
    },
    "Ophthalmology": {
        "dept": ["ophthal", "eye"],
        "kw": ["eye", "vision", "cataract", "ophthal", "spectacle", "glaucoma", "आँख", "आंख"],
    },
    "Dermatology": {
        "dept": ["dermat", "skin"],
        "kw": ["skin", "rash", "acne", "itching", "eczema", "psoriasis", "hair fall", "dermat", "त्वचा"],
    },
    "Gastroenterology": {
        "dept": ["gastro", "hepat", "liver"],
        "kw": ["stomach", "abdominal pain", "abdomen pain", "acidity", "gastric", "liver", "jaundice", "vomiting",
               "diarrh", "constipation", "gastro", "pet dard", "पेट"],
    },
    "Pulmonary Medicine": {
        "dept": ["pulmon", "respiratory", "chest medicine", "tb"],
        "kw": ["cough", "asthma", "lungs", "lung", "tuberculosis", " tb", "breathing problem", "pulmon", "wheez", "खांसी"],
    },
    "Nephrology": {
        "dept": ["nephro", "dialysis", "kidney"],
        "kw": ["kidney", "dialysis", "nephro", "creatinine", "गुर्दा"],
    },
    "Urology": {
        "dept": ["urolog"],
        "kw": ["urine", "urinary", "kidney stone", "prostate", "urolog", "पेशाब"],
    },
    "Obstetrics & Gynaecology": {
        "dept": ["obstet", "gynae", "gyne", "maternity", "women"],
        "kw": ["pregnan", "period", "menstrua", "delivery", "gynae", "gyne", "obstet", "pcos", "maternity",
               "गर्भ", "प्रसव"],
    },
    "Paediatrics": {
        "dept": ["paediat", "pediat", "neonat", "child"],
        "kw": ["child", "baby", "infant", "newborn", "kid", "paediat", "pediat", "बच्च", "शिशु"],
    },
    "Psychiatry": {
        "dept": ["psychiat", "mental"],
        "kw": ["anxiety", "depression", "stress", "insomnia", "mental health", "psychiat", "panic", "तनाव"],
    },
    "Dental": {
        "dept": ["dental", "dentist"],
        "kw": ["tooth", "teeth", "dental", "dentist", "gum", "दांत", "दाँत"],
    },
    "Oncology": {
        "dept": ["oncol", "cancer"],
        "kw": ["cancer", "tumour", "tumor", "chemo", "oncolog", "कैंसर"],
    },
    "Endocrinology": {
        "dept": ["endocrin", "diabet"],
        "kw": ["diabetes", "thyroid", "sugar level", "blood sugar", "endocrin", "hormone", "मधुमेह", "शुगर"],
    },
    "General Surgery": {
        "dept": ["general surgery", "laparoscop", "surgery"],
        "kw": ["hernia", "appendix", "gallbladder", "piles", "surgery", "surgeon"],
    },
    "General Medicine": {
        "dept": ["general medicine", "medicine", "physician", "internal"],
        "kw": ["fever", "cold", "flu", "weakness", "fatigue", "general physician", "physician", "body pain",
               "bukhar", "बुखार", "typhoid", "dengue", "malaria"],
    },
}
SPECIALTY_ALIASES = {
    "cardiologist": "Cardiology", "orthopedic": "Orthopaedics", "orthopaedic": "Orthopaedics",
    "neurologist": "Neurology", "dermatologist": "Dermatology", "gynecologist": "Obstetrics & Gynaecology",
    "gynaecologist": "Obstetrics & Gynaecology", "pediatrician": "Paediatrics", "paediatrician": "Paediatrics",
    "psychiatrist": "Psychiatry", "dentist": "Dental", "oncologist": "Oncology", "urologist": "Urology",
    "nephrologist": "Nephrology", "ophthalmologist": "Ophthalmology", "eye specialist": "Ophthalmology",
    "ent specialist": "ENT", "gastroenterologist": "Gastroenterology", "pulmonologist": "Pulmonary Medicine",
    "endocrinologist": "Endocrinology", "surgeon": "General Surgery",
}

# canonical facility -> aliases matched against facility lists and user text
FACILITIES: dict[str, list[str]] = {
    "MRI": ["mri", "magnetic resonance", "एमआरआई"],
    "CT Scan": ["ct scan", "ct-scan", "cat scan", " ct ", "सीटी"],
    "ICU": ["icu", "intensive care", "critical care", "nicu", "picu"],
    "X-Ray": ["x-ray", "xray", "x ray", "एक्स-रे"],
    "Ultrasound": ["ultrasound", "sonography", "usg"],
    "Laboratory": ["laboratory", "lab test", "blood test", "pathology", " lab", "diagnostic"],
    "Emergency": ["emergency", "casualty", "trauma"],
    "Pharmacy": ["pharmacy", "chemist", "medical store"],
    "Dialysis": ["dialysis"],
    "Blood Bank": ["blood bank"],
    "Ambulance": ["ambulance"],
}

EMERGENCY_PATTERNS = [
    r"chest pain", r"heart attack", r"can'?t breathe", r"cannot breathe", r"difficulty (in )?breathing",
    r"breathless", r"not breathing", r"unconscious", r"fainted", r"passed out", r"severe bleeding",
    r"bleeding (heavily|a lot|won'?t stop)", r"stroke", r"face (is )?droop", r"slurred speech", r"seizure",
    r"\bfits\b", r"suicid", r"kill myself", r"self[- ]harm", r"overdose", r"poison", r"snake ?bite",
    r"severe burn", r"road accident", r"accident", r"choking", r"head injury", r"heavy bleeding",
    r"सीने में दर्द", r"सांस (नहीं|लेने में)", r"बेहोश", r"दौरा", r"ज़हर", r"जहर", r"एक्सीडेंट",
    r"saans nahi", r"behosh",
]
EMERGENCY_RE = re.compile("|".join(EMERGENCY_PATTERNS), re.I)

HEALTH_TERMS = re.compile(
    r"hospital|clinic|doctor|dr\.?\s|physician|specialist|nurse|medical|medicine|health|disease|symptom|"
    r"pain|ache|fever|injur|treat|therapy|surgery|operation|diagnos|scan|\btests?\b|report|vaccin|"
    r"department|opd|ipd|icu|emergency|ambulance|pharmacy|blood|sugar|pressure|infection|virus|allerg|"
    r"pregnan|cancer|diet|nutrition|sick|\bill\b|illness|\bcure|prevent|checkup|check-up|appointment|"
    r"consult|aspatal|aspataal|dawai|dawa|ilaj|ilaaj|bimari|dard|"
    r"अस्पताल|डॉक्टर|दवा|इलाज|बीमारी|दर्द|स्वास्थ्य|जांच|जाँच",
    re.I,
)
OFF_TOPIC_TERMS = re.compile(
    r"\b(food|restaurant|pizza|burger|biryani|cafe|hotel booking|mall|shopping|shop for|buy (a|an)?\s*(phone|shoes|clothes)|"
    r"joke|funny|movie|film|song|music|cricket|football|ipl|match score|sports?|weather|stock|crypto|bitcoin|"
    r"python|javascript|java\b|code|coding|program(ming)?|sql|html|css|bug in|compile|game|recipe|travel|flight|train ticket|"
    r"politic|election|news)\b",
    re.I,
)
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|namaste|namaskar|good (morning|evening|afternoon)|नमस्ते)\W*$", re.I)
PRESCRIBE_RE = re.compile(r"(which|what) (medicine|tablet|drug|antibiotic)|prescri|dosage|dose of|should i take", re.I)
DIAGNOSE_RE = re.compile(r"do i have|am i (suffering|having)|what disease do i|diagnose me|is it cancer", re.I)
INFO_RE = re.compile(
    r"^(what|why|how|when|which) (is|are|causes?|does|do|to|can)\b|symptoms? of|causes? of|prevent|treatment (for|of)|"
    r"tell me about|explain|information (on|about)|kya hai|क्या है",
    re.I,
)
DISCOVERY_RE = re.compile(
    r"hospital|clinic|doctor|specialist|where can i|where (is|are)|near( me|by|est)?|find|visit|which hospital|"
    r"available|availability|department|facility|facilities|appointment|consult|aspatal|अस्पताल|डॉक्टर|kahan|कहाँ|कहां",
    re.I,
)
DOCTOR_AVAIL_RE = re.compile(r"doctors?.*(available|availability|today|now|on duty)|(available|on duty).*doctors?", re.I)
NEARBY_RE = re.compile(r"near( me|by|est)?|close to me|around me|paas|पास|nazdeek|नज़दीक|नजदीक", re.I)


def detect_specialty(text: str) -> str | None:
    t = f" {text.lower()} "
    for alias, spec in SPECIALTY_ALIASES.items():
        if alias in t:
            return spec
    best, best_len = None, 0
    for spec, d in SPECIALTIES.items():
        for kw in d["kw"]:
            if kw in t and len(kw) > best_len:
                best, best_len = spec, len(kw)
    return best


def detect_facility(text: str) -> str | None:
    t = f" {text.lower()} "
    for fac, aliases in FACILITIES.items():
        if any(a in t for a in aliases):
            return fac
    return None


RATE_RE = re.compile(r"\b(cghs|rates?|costs?|charges?|price|fees?|kitna|kharcha)\b|खर्च|शुल्क|कीमत", re.I)
_RATE_WORDS = re.compile(r"\b(cghs|aiims|bhopal|rates?|costs?|charges?|price|fees?|kitna|kharcha|what|is|the|of|for|in|at|how|much|does|cost|government|govt)\b|\?", re.I)


def classify(text: str) -> str:
    """Lightweight intent classification before any retrieval."""
    if EMERGENCY_RE.search(text):
        return "emergency"
    if GREETING_RE.match(text):
        return "greeting"
    health = bool(HEALTH_TERMS.search(text)) or detect_specialty(text) is not None or detect_facility(text) is not None
    if not health:
        return "off_topic"
    if OFF_TOPIC_TERMS.search(text) and not (detect_specialty(text) or detect_facility(text) or re.search(r"hospital|doctor|clinic|अस्पताल", text, re.I)):
        return "off_topic"
    if PRESCRIBE_RE.search(text):
        return "prescription_request"
    if DIAGNOSE_RE.search(text):
        return "diagnosis_request"
    if DOCTOR_AVAIL_RE.search(text):
        return "doctor_availability"
    if INFO_RE.search(text) and not re.search(r"which hospital|where can i|hospital (near|in)|find", text, re.I):
        return "health_info"
    if DISCOVERY_RE.search(text) or detect_specialty(text) or detect_facility(text):
        return "discovery"
    return "health_info"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


# ----------------------------------------------------------------------------- merged directory
def _published_opd(hospital_id: str) -> dict[str, Any] | None:
    """Department OPD timings from a supplied sheet: published hours, NOT live doctor availability."""
    try:
        from app import reference_rates

        for rec in reference_rates.bhopal_supplement().get("hospitals", []):
            if rec.get("catalogue_id") == hospital_id and rec.get("published_opd_hours"):
                return {"rows": rec["published_opd_hours"], "status": "unverified_user_supplied",
                        "note": "Published OPD timings, not live availability. Confirm with the hospital before visiting."}
    except Exception:
        return None
    return None


class HospitalDirectory:
    """Catalogue facilities merged with the admin overlay (overrides, doctors, facility status)."""

    def __init__(self, repo, store: AdminStore) -> None:
        self.repo = repo
        self.store = store

    def all(self) -> list[dict[str, Any]]:
        overrides = self.store.all_overrides()
        doctors_by_h: dict[str, list[dict[str, Any]]] = {}
        for d in self.store.list_doctors():
            doctors_by_h.setdefault(d["hospital_id"], []).append(d)
        fstat_by_h: dict[str, list[dict[str, Any]]] = {}
        for fs in self.store.facility_statuses():
            fstat_by_h.setdefault(fs["hospital_id"], []).append(fs)
        return [self._merge(f, overrides.get(f["hospital_id"]), doctors_by_h.get(f["hospital_id"], []),
                            fstat_by_h.get(f["hospital_id"], [])) for f in self.repo.get_facilities()]

    def get(self, hospital_id: str) -> dict[str, Any] | None:
        for f in self.repo.get_facilities():
            if f["hospital_id"] == hospital_id:
                return self._merge(f, self.store.get_override(hospital_id), self.store.list_doctors(hospital_id),
                                   self.store.facility_statuses(hospital_id))
        return None

    @staticmethod
    def _merge(f: dict[str, Any], ov: dict[str, Any] | None, doctors: list[dict[str, Any]], fstats: list[dict[str, Any]]) -> dict[str, Any]:
        ov = ov or {}
        lat, lng, coord_src = f.get("latitude"), f.get("longitude"), (("osm_geocoded_approx" if f.get("coordinate_status") == "osm_geocoded_approx" else "catalogue_verified")
                                                      if f.get("latitude") is not None else None)
        if ov.get("latitude") is not None and ov.get("longitude") is not None:
            lat, lng, coord_src = ov["latitude"], ov["longitude"], "hospital_admin"
        departments = ov.get("departments") if ov.get("departments") is not None else list(f.get("specialties") or [])
        listed_facilities = ov.get("facilities") if ov.get("facilities") is not None else list(f.get("facilities") or [])
        status_map = {s["facility"]: s for s in fstats}
        facility_rows = [
            {"facility": s["facility"], "status": s["status"], "note": s.get("note") or "", "updated_at": s["updated_at"], "confirmed": True}
            for s in fstats
        ]
        for name in listed_facilities:
            if name not in status_map:
                facility_rows.append({"facility": name, "status": "listed", "note": "", "updated_at": None, "confirmed": False})
        doc_rows = [
            {
                "doctor_id": d["doctor_id"], "name": d["name"], "specialization": d["specialization"],
                "department": d.get("department") or "", "consultation_hours": d.get("consultation_hours") or "",
                "status": d["status"], "status_updated_at": d.get("status_updated_at"), "origin": d["origin"],
                "source_url": d.get("source_url"),
            }
            for d in doctors
        ]
        phone = ov.get("phone") or f.get("phone")
        name = ov.get("hospital_name") or f["hospital_name"]
        address = ov.get("address") or f.get("address")
        if lat is not None and lng is not None:
            directions = f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"
            osm = f"https://www.openstreetmap.org/directions?to={lat}%2C{lng}"
        else:
            directions = f.get("map_search")
            osm = None
        return {
            "hospital_id": f["hospital_id"],
            "hospital_name": name,
            "category": f.get("category"),
            "district": f.get("district"),
            "city": f.get("city"),
            "address": address,
            "phone": phone,
            "email": f.get("email"),
            "website": f.get("official_website"),
            "source_url": f.get("source_url"),
            "verification_status": f.get("verification_status"),
            "latitude": lat,
            "longitude": lng,
            "coordinate_source": coord_src,
            "departments": departments,
            "facilities": facility_rows,
            "doctors": doc_rows,
            "published_opd_hours": _published_opd(f["hospital_id"]),
            "opd_timings": f.get("opd_timings"),
            "emergency_timings": f.get("emergency_timings"),
            "directions_url": directions,
            "osm_directions_url": osm,
            "profile_updated_at": ov.get("updated_at"),
        }


def _matches_specialty(h: dict[str, Any], spec: str) -> tuple[bool, list[dict[str, Any]]]:
    aliases = SPECIALTIES.get(spec, {}).get("dept", [spec.lower()])
    dept_hit = any(any(a in _norm(dep) for a in aliases) for dep in h["departments"])
    docs = [d for d in h["doctors"] if any(a in _norm(d["specialization"] + " " + d["department"]) for a in aliases)]
    return dept_hit or bool(docs), docs


def _facility_match(h: dict[str, Any], fac: str) -> dict[str, Any] | None:
    aliases = [a.strip() for a in FACILITIES.get(fac, [fac.lower()])]
    best = None
    for row in h["facilities"]:
        nm = f" {_norm(row['facility'])} "
        if any(a in nm for a in aliases) or _norm(fac) in nm:
            if row["confirmed"]:
                return row
            best = best or row
    if best is None and fac != "Emergency":
        # Some catalogue entries list a diagnostic service as a department (e.g. "MRI")
        for dep in h["departments"]:
            if any(a in f" {_norm(dep)} " for a in aliases):
                return {"facility": dep, "status": "listed", "note": "", "updated_at": None, "confirmed": False}
    return best


def search_hospitals(
    directory: HospitalDirectory,
    *,
    specialty: str | None = None,
    facility: str | None = None,
    district: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    only_available_doctors: bool = False,
    emergency: bool = False,
    limit: int = 6,
    query: str | None = None,
) -> list[dict[str, Any]]:
    results = []
    q = _norm(query or "")
    for h in directory.all():
        if district and _norm(h["district"]) != _norm(district):
            continue
        if q and q not in _norm(h["hospital_name"]) and q not in _norm(h.get("address") or ""):
            continue
        score = 0.0
        reasons: list[str] = []
        matched_docs: list[dict[str, Any]] = []
        if specialty:
            ok, matched_docs = _matches_specialty(h, specialty)
            if not ok:
                continue
            score += 3
            reasons.append(f"{specialty} department listed")
        fac_row = None
        if facility:
            fac_row = _facility_match(h, facility)
            if not fac_row:
                continue
            if fac_row["status"] == "unavailable":
                score -= 2
                reasons.append(f"{facility} marked unavailable")
            elif fac_row["status"] == "available":
                score += 3
                reasons.append(f"{facility} available")
            elif fac_row["status"] == "limited":
                score += 1.5
                reasons.append(f"{facility} limited")
            else:
                score += 1
                reasons.append(f"{facility} listed (availability not confirmed)")
        if emergency:
            fac_row = _facility_match(h, "Emergency")
            if not fac_row or fac_row["status"] == "unavailable":
                continue
            score += 2 if fac_row["status"] == "available" else 1
        avail_docs = [d for d in (matched_docs or h["doctors"]) if d["status"] == "available"]
        if only_available_doctors and not avail_docs:
            continue
        if avail_docs:
            score += 2
            reasons.append(f"{len(avail_docs)} doctor(s) marked available")
        if h["phone"]:
            score += 0.3
        distance = None
        if lat is not None and lng is not None and h["latitude"] is not None and h["longitude"] is not None:
            distance = round(haversine_km(lat, lng, h["latitude"], h["longitude"]), 1)
        results.append({**h, "match_score": round(score, 2), "match_reasons": reasons,
                        "matched_doctors": matched_docs, "available_doctors": avail_docs,
                        "matched_facility": fac_row, "distance_km": distance})

    def sort_key(r: dict[str, Any]):
        # With a known user location: relevance band first, then distance (unknown distance last)
        return (-round(r["match_score"]), r["distance_km"] if r["distance_km"] is not None else 1e9, -r["match_score"], r["hospital_name"])

    results.sort(key=sort_key)
    return results[:limit]


# ----------------------------------------------------------------------------- assistant
class CareAssistant:
    def __init__(self, directory: HospitalDirectory, rag_getter=None, llm=None) -> None:
        self.directory = directory
        self.rag_getter = rag_getter or (lambda: None)
        self.llm = llm

    def _location_context(self, text: str, lat: float | None, lng: float | None, district: str | None) -> dict[str, Any]:
        d = infer_district_from_text(text) or district
        return {"lat": lat, "lng": lng, "district": d, "has_gps": lat is not None and lng is not None}

    def _reference_rates(self, text: str, district: str) -> dict[str, Any] | None:
        """Government reference rates (CGHS ceiling / AIIMS Bhopal charge). Lookup only, no prediction."""
        try:
            from app import reference_rates
        except Exception:
            return None
        if not reference_rates.available():
            return None
        q = " ".join(_RATE_WORDS.sub(" ", text).split())
        if len(q) < 2:
            return None
        res = reference_rates.search(q, district=district, limit=5)
        if not res["cghs"] and not res["aiims_bhopal"]:
            return None
        lines = []
        for c in res["cghs"][:5]:
            r = c["tier_rates_inr"]
            lines.append(f"- CGHS {c['code']} {c['name']}: NABH Rs {r.get('nabh')}, Non-NABH Rs {r.get('non_nabh')} (Tier {res['cghs_city_tier']})")
        for a in res["aiims_bhopal"][:3]:
            lines.append(f"- AIIMS Bhopal - {a['name']}: Rs {' / '.join(str(int(p)) for p in a['prices_inr'])}")
        reply = "Government reference rates I found:\n" + "\n".join(lines) + "\n\n" + res["disclaimer"]
        return {"reply": reply, "reference_rates": res,
                "sources": [{"title": "CGHS revised rates (OM 03.10.2025, effective 13.10.2025)", "url": "https://cghs.mohfw.gov.in"},
                            {"title": "AIIMS Bhopal rate list", "url": "https://aiimsbhopal.edu.in"}]}

    def chat(self, message: str, *, lat: float | None = None, lng: float | None = None, district: str | None = None,
             previous_specialty: str | None = None, previous_facility: str | None = None) -> dict[str, Any]:
        text = (message or "").strip()
        intent = classify(text)
        loc = self._location_context(text, lat, lng, district)
        base = {"intent": intent, "disclaimer": DISCLAIMER, "hospitals": [], "sources": [], "specialty": None,
                "facility": None, "needs_location": False, "location": loc, "emergency_number": "112"}

        if intent == "emergency":
            hospitals = search_hospitals(self.directory, emergency=True, district=None if loc["has_gps"] else loc["district"],
                                         lat=lat, lng=lng, limit=5)
            return {**base, "reply": EMERGENCY_REPLY, "emergency": True, "hospitals": hospitals,
                    "needs_location": not loc["has_gps"] and not loc["district"]}

        if intent == "greeting":
            return {**base, "reply": "Hello! Tell me your symptom or what you need — for example \"I have knee pain\", "
                                      "\"I need a cardiologist\" or \"Where can I find an MRI?\" — and share your location "
                                      "so I can show nearby hospitals."}

        if intent == "off_topic":
            return {**base, "reply": OFF_TOPIC_REPLY, "rejected": True}

        specialty = detect_specialty(text) or (previous_specialty if re.search(r"\b(there|it|that|same|nearby|near me)\b", text, re.I) else None)
        facility = detect_facility(text) or (previous_facility if not specialty and re.search(r"\b(there|it|that|same|nearby|near me)\b", text, re.I) else None)
        base["specialty"], base["facility"] = specialty, facility

        if intent in ("prescription_request", "diagnosis_request"):
            msg = ("I can't prescribe medicines or doses. " if intent == "prescription_request" else "I can't diagnose conditions. ")
            if specialty:
                msg += f"A doctor in {specialty} can assess this properly. Here are hospitals with that department."
                hospitals = search_hospitals(self.directory, specialty=specialty, district=None if loc["has_gps"] else loc["district"],
                                             lat=lat, lng=lng)
            else:
                msg += "Please consult a General Medicine doctor, who can assess you and refer you if needed."
                hospitals = search_hospitals(self.directory, specialty="General Medicine",
                                             district=None if loc["has_gps"] else loc["district"], lat=lat, lng=lng)
            return {**base, "reply": msg, "hospitals": hospitals, "needs_location": not loc["has_gps"] and not loc["district"]}

        if intent in ("health_info", "discovery") and RATE_RE.search(text) and not re.search(r"which hospital|near me|nearby", text, re.I):
            ref = self._reference_rates(text, loc["district"] or "Bhopal")
            if ref:
                return {**base, "intent": "reference_rates", **ref}

        if intent == "health_info":
            info = self._rag_answer(text, district=loc["district"])
            reply = info["reply"]
            if specialty:
                reply += f"\n\nFor an in-person assessment, the relevant department is {specialty}. Ask me \"Which hospital has {specialty}?\" to see options."
            return {**base, "reply": reply, "sources": info["sources"], "rag": info.get("meta", {})}

        # ---------------- discovery (hospitals / doctors / facilities / nearby)
        only_avail = intent == "doctor_availability"
        nearby = bool(NEARBY_RE.search(text))
        if not specialty and not facility and not only_avail and not nearby and not re.search(r"hospital|clinic|अस्पताल|aspatal", text, re.I):
            info = self._rag_answer(text, district=loc["district"])
            return {**base, "intent": "health_info", "reply": info["reply"], "sources": info["sources"]}

        hospitals = search_hospitals(
            self.directory, specialty=specialty, facility=facility,
            district=None if loc["has_gps"] else loc["district"], lat=lat, lng=lng, only_available_doctors=only_avail,
        )
        needs_location = not loc["has_gps"] and not loc["district"]
        what = " and ".join(x for x in [f"the {specialty} department" if specialty else "", f"{facility} facilities" if facility else ""] if x)
        parts = []
        if specialty and detect_specialty(text) and not re.search(specialty.split()[0][:5], text, re.I):
            parts.append(f"Based on what you described, the relevant specialty is **{specialty}**.")
        if hospitals:
            where = (" near your location" if loc["has_gps"] else f" in {loc['district']}" if loc["district"] else "")
            if only_avail:
                parts.append(f"These hospitals{where} have doctors marked available by the hospital itself:")
            else:
                parts.append(f"I found {len(hospitals)} hospital(s){where}" + (f" with {what}" if what else "") + " from the verified directory.")
            known = [h for h in hospitals if h["distance_km"] is not None]
            if loc["has_gps"] and known:
                parts.append(f"Nearest with known coordinates: {known[0]['hospital_name']} (~{known[0]['distance_km']} km, straight line"
                             + (", approximate map position)." if known[0].get("coordinate_source") == "osm_geocoded_approx" else ")."))
        else:
            if only_avail:
                parts.append("No hospital has marked a doctor as available right now" + (f" in {loc['district']}" if loc["district"] else "") +
                             ". Availability is only shown when the hospital confirms it — please call the hospital.")
            else:
                parts.append("I couldn't find a hospital in the directory" + (f" in {loc['district']}" if loc["district"] else "") +
                             (f" with {what}" if what else "") + ". Try a nearby district, or share your location.")
        if needs_location:
            parts.append("Share your location (GPS) or type your city/area so I can sort hospitals by distance.")
        return {**base, "reply": " ".join(parts), "hospitals": hospitals, "needs_location": needs_location}

    # ------------------------------------------------------------------ RAG
    def _rag_answer(self, text: str, district: str | None = None) -> dict[str, Any]:
        rag = self.rag_getter()
        if rag is None:
            return {"reply": "The knowledge base is still loading. Please try again in a moment, or ask me to find a hospital or doctor.",
                    "sources": []}
        res = rag.retrieve(text, locale="en", top_k=4)
        cits = [c for c in res.get("citations", []) if c.get("snippet")]
        # Keep general-knowledge collections first; hospital catalogue chunks are answered from the DB instead
        cits.sort(key=lambda c: 0 if c.get("collection") in ("medical_guidelines", "diagnostics", "government", "insurance") else 1)
        sources = [
            {"title": c.get("title") or "Source", "organization": c.get("organization"), "url": c.get("source_url"),
             "snippet": c.get("snippet"), "collection": c.get("collection")}
            for c in cits[:3]
        ]
        if not sources:
            return {"reply": "I couldn't find this in the validated knowledge base. Please consult a doctor; I can help you find one.",
                    "sources": []}
        reply = None
        if self.llm is not None:
            try:
                context = "\n\n".join(f"[{i + 1}] {s['title']}: {s['snippet']}" for i, s in enumerate(sources))
                r = self.llm.chat_completion(
                    [
                        {"role": "system", "content": (
                            "You are a healthcare information assistant for India. Answer ONLY from the numbered sources. "
                            "Cite like [1]. Do not diagnose, do not prescribe medicines or doses. Max 90 words. "
                            "If the sources don't answer, say so.")},
                        {"role": "user", "content": f"Question: {text}\n\nSources:\n{context}"},
                    ],
                    max_tokens=220,
                )
                if r.text and not r.error:
                    reply = r.text.strip()
            except Exception:
                reply = None
        if not reply:
            reply = "From the validated knowledge base: " + " ".join(
                f"[{i + 1}] {s['snippet'][:220].rstrip()}…" for i, s in enumerate(sources[:2])
            )
        return {"reply": reply, "sources": sources, "meta": {"vector_hits": res.get("vector_hit_count"), "bm25_hits": res.get("bm25_hit_count")}}
