"""Official registry of all 55 districts of Madhya Pradesh (10 administrative divisions).

Contains public administrative geography only (English name, Hindi name, division,
common spelling/Hinglish aliases, and official NIC district portal URL).
No hospital pricing or restricted third-party records are stored here.
"""

from __future__ import annotations

from typing import Any

# Each entry: (name, name_hi, division, division_hi, nic_slug, aliases)
_RAW_DISTRICTS: list[tuple[str, str, str, str, str, list[str]]] = [
    ("Agar Malwa", "आगर मालवा", "Ujjain", "उज्जैन", "agarmalwa", ["agar", "agarmalwa", "agar-malwa", "आगर"]),
    ("Alirajpur", "अलीराजपुर", "Indore", "इंदौर", "alirajpur", ["ali rajpur", "alirajpr"]),
    ("Anuppur", "अनूपपुर", "Shahdol", "शहडोल", "anuppur", ["anupur", "anuppr"]),
    ("Ashoknagar", "अशोकनगर", "Gwalior", "ग्वालियर", "ashoknagar", ["ashok nagar", "ashokngr"]),
    ("Balaghat", "बालाघाट", "Jabalpur", "जबलपुर", "balaghat", ["balaght", "balaghaat"]),
    ("Barwani", "बड़वानी", "Indore", "इंदौर", "barwani", ["badwani", "barvani"]),
    ("Betul", "बैतूल", "Narmadapuram", "नर्मदापुरम", "betul", ["betool", "baitul"]),
    ("Bhind", "भिंड", "Chambal", "चंबल", "bhind", ["bhnd"]),
    ("Bhopal", "भोपाल", "Bhopal", "भोपाल", "bhopal", ["bhopl", "bhpaal", "bhopal city", "bhpl", "भोपाल शहर"]),
    ("Burhanpur", "बुरहानपुर", "Indore", "इंदौर", "burhanpur", ["burhanpr", "burhanpoor"]),
    ("Chhatarpur", "छतरपुर", "Sagar", "सागर", "chhatarpur", ["chatarpur", "chhatarpr", "chhatarpoor"]),
    ("Chhindwara", "छिंदवाड़ा", "Jabalpur", "जबलपुर", "chhindwara", ["chindwara", "chhindwada", "chindwada"]),
    ("Damoh", "दमोह", "Sagar", "सागर", "damoh", ["dmoh"]),
    ("Datia", "दतिया", "Gwalior", "ग्वालियर", "datia", ["datiya"]),
    ("Dewas", "देवास", "Ujjain", "उज्जैन", "dewas", ["devas", "dews"]),
    ("Dhar", "धार", "Indore", "इंदौर", "dhar", ["dhaur"]),
    ("Dindori", "डिंडोरी", "Jabalpur", "जबलपुर", "dindori", ["dindory", "डिंडौरी"]),
    ("Guna", "गुना", "Gwalior", "ग्वालियर", "guna", ["gunaa"]),
    ("Gwalior", "ग्वालियर", "Gwalior", "ग्वालियर", "gwalior", ["gwalir", "gwalor", "gwl", "gwalyor", "ग्वालियर शहर"]),
    ("Harda", "हरदा", "Narmadapuram", "नर्मदापुरम", "harda", ["hardaa"]),
    ("Indore", "इंदौर", "Indore", "इंदौर", "indore", ["indor", "indr", "indaur", "indore city", "इन्दौर"]),
    ("Jabalpur", "जबलपुर", "Jabalpur", "जबलपुर", "jabalpur", ["jblpur", "jabalpr", "jbp", "jabalpoor"]),
    ("Jhabua", "झाबुआ", "Indore", "इंदौर", "jhabua", ["jhabuaa"]),
    ("Katni", "कटनी", "Jabalpur", "जबलपुर", "katni", ["katnee", "mudwara", "murwara"]),
    ("Khandwa", "खंडवा", "Indore", "इंदौर", "khandwa", ["east nimar", "khandva", "khandwa east nimar", "पूर्व निमाड़"]),
    ("Khargone", "खरगोन", "Indore", "इंदौर", "khargone", ["khargon", "west nimar", "khargone west nimar", "पश्चिम निमाड़"]),
    ("Maihar", "मैहर", "Rewa", "रीवा", "maihar", ["mayhar", "maihr"]),
    ("Mandla", "मंडला", "Jabalpur", "जबलपुर", "mandla", ["mandala", "mandlaa"]),
    ("Mandsaur", "मंदसौर", "Ujjain", "उज्जैन", "mandsaur", ["mandsor", "mandsar"]),
    ("Mauganj", "मऊगंज", "Rewa", "रीवा", "mauganj", ["maugunj", "maoganj"]),
    ("Morena", "मुरैना", "Chambal", "चंबल", "morena", ["muraina", "moraina"]),
    ("Narmadapuram", "नर्मदापुरम", "Narmadapuram", "नर्मदापुरम", "narmadapuram", ["hoshangabad", "hosangabad", "होशंगाबाद"]),
    ("Narsinghpur", "नरसिंहपुर", "Jabalpur", "जबलपुर", "narsinghpur", ["narsingpur", "narsimhapur", "narsinghpr"]),
    ("Neemuch", "नीमच", "Ujjain", "उज्जैन", "neemuch", ["nimuch", "neemch"]),
    ("Niwari", "निवाड़ी", "Sagar", "सागर", "niwari", ["niwadi", "nivari"]),
    ("Pandhurna", "पांढुर्ना", "Jabalpur", "जबलपुर", "pandhurna", ["pandurna", "pandhurnaa", "पांढुर्णा"]),
    ("Panna", "पन्ना", "Sagar", "सागर", "panna", ["panaa"]),
    ("Raisen", "रायसेन", "Bhopal", "भोपाल", "raisen", ["raysen", "raisn"]),
    ("Rajgarh", "राजगढ़", "Bhopal", "भोपाल", "rajgarh", ["rajgadh", "rajgar"]),
    ("Ratlam", "रतलाम", "Ujjain", "उज्जैन", "ratlam", ["ratlm", "ratlaam"]),
    ("Rewa", "रीवा", "Rewa", "रीवा", "rewa", ["riva", "reewa"]),
    ("Sagar", "सागर", "Sagar", "सागर", "sagar", ["saagar", "sagr"]),
    ("Satna", "सतना", "Rewa", "रीवा", "satna", ["satnaa"]),
    ("Sehore", "सीहोर", "Bhopal", "भोपाल", "sehore", ["sihore", "sehor"]),
    ("Seoni", "सिवनी", "Jabalpur", "जबलपुर", "seoni", ["sivni", "seony"]),
    ("Shahdol", "शहडोल", "Shahdol", "शहडोल", "shahdol", ["shahdl", "sahdol"]),
    ("Shajapur", "शाजापुर", "Ujjain", "उज्जैन", "shajapur", ["shajapr", "sajapur"]),
    ("Sheopur", "श्योपुर", "Chambal", "चंबल", "sheopur", ["shyopur", "sheopr"]),
    ("Shivpuri", "शिवपुरी", "Gwalior", "ग्वालियर", "shivpuri", ["shivpri", "sivpuri"]),
    ("Sidhi", "सीधी", "Rewa", "रीवा", "sidhi", ["seedhi"]),
    ("Singrauli", "सिंगरौली", "Rewa", "रीवा", "singrauli", ["waidhan", "singroli", "बैढ़न"]),
    ("Tikamgarh", "टीकमगढ़", "Sagar", "सागर", "tikamgarh", ["tikamgadh", "tikmgadh"]),
    ("Ujjain", "उज्जैन", "Ujjain", "उज्जैन", "ujjain", ["ujjan", "ujjn", "ujain"]),
    ("Umaria", "उमरिया", "Shahdol", "शहडोल", "umaria", ["umariya"]),
    ("Vidisha", "विदिशा", "Bhopal", "भोपाल", "vidisha", ["vidisa", "vidishaa"]),
]

assert len(_RAW_DISTRICTS) == 55, f"Expected 55 MP districts, got {len(_RAW_DISTRICTS)}"

MP_DISTRICTS: list[dict[str, Any]] = [
    {
        "district_id": f"mp-{slug}",
        "name": name,
        "name_hi": name_hi,
        "division": division,
        "division_hi": division_hi,
        "state": "Madhya Pradesh",
        "location_label": f"{name}, Madhya Pradesh",
        "nic_url": f"https://{slug}.nic.in/",
        "aliases": [name.lower(), name_hi, *aliases],
    }
    for name, name_hi, division, division_hi, slug, aliases in _RAW_DISTRICTS
]

DISTRICT_BY_NAME: dict[str, dict[str, Any]] = {d["name"].lower(): d for d in MP_DISTRICTS}
DISTRICT_NAMES: list[str] = [d["name"] for d in MP_DISTRICTS]


def get_district_info(name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    return DISTRICT_BY_NAME.get(name.strip().lower())


def infer_district_from_text(text: str | None) -> str | None:
    """Extract canonical MP district name from an address or location string."""
    if not text:
        return None
    lower = text.lower()
    # Check longest names first to avoid substring collisions
    for d in sorted(MP_DISTRICTS, key=lambda x: len(x["name"]), reverse=True):
        if d["name"].lower() in lower:
            return d["name"]
    for d in MP_DISTRICTS:
        for alias in d["aliases"]:
            if len(alias) >= 4 and alias.lower() in lower:
                return d["name"]
    return None
