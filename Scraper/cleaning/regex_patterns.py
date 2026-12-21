"""Reusable, well-tested regex patterns for Indian healthcare document extraction."""

from __future__ import annotations

import re

# Indian phone numbers (landlines with STD codes & mobile +91/6-9xxxxxxxxx)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?)?(?:0\d{2,4}[\s-]?\d{6,8}|[6-9]\d{4}[\s-]?\d{5}|[6-9]\d{9}|1800[\s-]?\d{3}[\s-]?\d{4}|14555|112|108)(?!\d)"
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)

# Indian 6-digit PIN code (starts 1-8)
PIN_CODE_RE = re.compile(r"(?<!\d)[1-8]\d{5}(?!\d)")

# Indian currency (₹ / Rs. / INR, including Indian lakh/crore grouping)
CURRENCY_INR_RE = re.compile(
    r"(?:₹|Rs\.?|INR)\s*([\d]{1,3}(?:,\d{2})*(?:,\d{3})(?:\.\d{1,2})?|[\d]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

# Price range: ₹500 - ₹1,200 / Rs. 500 to 1200
PRICE_RANGE_RE = re.compile(
    r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d{1,2})?)\s*(?:-|–|—|to)\s*(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

# Dates: YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, DD Mon YYYY
DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4})\b",
    re.IGNORECASE,
)

# Document identifiers (CGHS, PM-JAY package codes, GO numbers, circulars)
DOC_ID_RE = re.compile(
    r"\b(?:PMJAY[-/A-Z0-9]+|CGHS[-/A-Z0-9]+|AB[-/]?PMJAY|STW[-/A-Z0-9]+|GO\s*No\.?\s*[A-Z0-9/-]+|F\.?\s*No\.?\s*[A-Z0-9/-]+|[A-Z]{2,5}-\d{2,5}[A-Z]?)\b",
    re.IGNORECASE,
)

# Room categories
ROOM_CATEGORY_RE = re.compile(
    r"\b(general\s+ward|semi[\s-]?private(?:\s+room|\s+ward)?|private\s+(?:room|ward)|deluxe\s+room|super\s+deluxe|single\s+room|twin\s+sharing|icu|iccu|nicu|picu|hdu|emergency\s+bed|day\s+care)\b",
    re.IGNORECASE,
)

# Medical specialties
SPECIALTY_RE = re.compile(
    r"\b(cardiology|neurology|neurosurgery|orthopaedics?|orthopedics?|ophthalmology|gynaecology|gynecology|obstetrics|paediatrics?|pediatrics?|dermatology|ent|otolaryngology|urology|nephrology|gastroenterology|oncology|pulmonology|psychiatry|radiology|pathology|internal\s+medicine|general\s+medicine|general\s+surgery|anaesthesiology|anesthesiology|physiotherapy|dentistry|emergency\s+medicine)\b",
    re.IGNORECASE,
)

# Diagnostic tests & imaging
DIAGNOSTIC_TEST_RE = re.compile(
    r"\b(complete\s+blood\s+count|cbc|hemogram|haemoglobin|hemoglobin|hba1c|lipid\s+profile|liver\s+function\s+test|lft|kidney\s+function\s+test|kft|rft|thyroid\s+profile|tsh|urine\s+routine|ecg|electrocardiogram|2d\s+echo|echocardiogram|tmt|chest\s+x[\s-]?ray(?:\s+(?:pa|ap|lateral))?|x[\s-]?ray|mri(?:\s+(?:brain|knee|spine|shoulder|abdomen))?|ct\s+scan|hrct|ultrasound|usg|sonography|biopsy|mammography|blood\s+sugar|glucose)\b",
    re.IGNORECASE,
)

# Common procedures
PROCEDURE_RE = re.compile(
    r"\b(cataract(?:\s+surgery)?|angioplasty|angiography|bypass\s+surgery|cabg|appendectomy|cholecystectomy|hernia\s+repair|normal\s+delivery|caesarean|c[\s-]?section|knee\s+replacement|hip\s+replacement|dialysis|chemotherapy|radiotherapy|endoscopy|colonoscopy|tonsillectomy|laparoscopic\s+surgery|biopsy)\b",
    re.IGNORECASE,
)

# Hospital / healthcare facility names
HOSPITAL_NAME_RE = re.compile(
    r"\b((?:AIIMS|BMHRC|Hamidia|Bansal|Chirayu|Narmada|Noble|R\.?\s*K\.?|People'?s|Lakshmi\s+Narayan|Bombay|Choithram|CHL|Shalby|Medanta|Apollo|Fortis|Max|MY|District|Civil|Government|Govt\.?|Sardar\s+Vallabhbhai|Jaya\s+Arogya|NSCB|Maharaja\s+Yeshwantrao)\s+[A-Za-z&.,' ]{0,45}?(?:Hospital|Medical\s+College|Institute(?:\s+of\s+Medical\s+Sciences)?|Research\s+Centre|Centre|Clinic|Diagnostic[s]?|Pathology))\b",
    re.IGNORECASE,
)

# Headings (Markdown, numbered sections, ALL-CAPS short lines)
HEADING_RE = re.compile(
    r"^(?:#{1,6}\s+.+|\d+(?:\.\d+){0,3}\s+[A-Z][^\n]{3,90}|[A-Z][A-Z0-9\s,&/()-]{4,70})$"
)

# Medical department names
DEPARTMENT_RE = re.compile(
    r"\b((?:department|dept\.?)\s+of\s+[A-Za-z&\s-]{3,45}|[A-Za-z&\s-]{3,35}\s+(?:department|dept\.?|unit|wing|ward|opd|ipd))\b",
    re.IGNORECASE,
)
