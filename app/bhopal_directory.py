"""Public Bhopal directory. Keep real providers independent of illustrative tariffs."""
import re

DIVISION = "https://bhopaldivisionmp.nic.in/en/public-utility-category/hospitals/"
DISTRICT = "https://bhopal.nic.in/en/public-utility-category/hospitals/"
NETWORK = "https://www.dredge-india.com/files/vidal-hosp-list.pdf#page=37"
JP_RATES = "https://www.freepressjournal.in/bhopal/bhopal-jp-hospital-introduces-affordable-mri-services-with-state-of-the-art-15-tesla-machine-check-full-rate-list-below"
BANSAL = "https://bansalhospital.com/mri-scan-centre-in-bhopal/"
BMHRC = "https://bmhrc.ac.in/content/2724_1_Contact-no-for-Radiology.aspx"

# ID, display name, locality, search aliases, directory source
ROWS = [
    ("hamidia", "Hamidia Hospital", "Royal Market, Sultania Road", "hamidia|हमीदिया|royal market|रॉयल मार्केट", DIVISION),
    ("jp", "Government Jai Prakash District Hospital", "Tulsi Nagar, Shivaji Nagar", "jp hospital|jp district|jai prakash|जेपी|जयप्रकाश|tulsi nagar|shivaji nagar", DISTRICT),
    ("aiims", "AIIMS Bhopal", "Saket Nagar", "aiims|एम्स|saket nagar|साकेत नगर", DIVISION),
    ("bansal", "Bansal Hospital", "Shahpura", "bansal|बंसल|shahpura|शाहपुरा", BANSAL),
    ("bmhrc", "Bhopal Memorial Hospital and Research Centre", "Raisen Bypass Road", "bhopal memorial|bmhrc|भोपाल मेमोरियल|raisen bypass", BMHRC),
    ("national", "National Hospital", "Arera Colony", "national hospital|नेशनल हॉस्पिटल|arera colony|अरेरा", NETWORK),
    ("medistar", "Medistar Hospital", "Arera Colony", "medistar|मेडिस्टार|arera colony|अरेरा", NETWORK),
    ("rk", "R.K. Hospital and Research Centre", "Indrapuri", "r\\.?k\\.? hospital|इंद्रपुरी|indrapuri", NETWORK),
]
COORDS = {"bansal":[23.1994844,77.4178735], "national":[23.2169767,77.4339887],
          "medistar":[23.2025682,77.4352843], "rk":[23.252821,77.462429]}
JP = {"brain": ("Brain plain", "₹1,338"), "knee": ("Knee plain", "₹1,423"),
      "shoulder": ("Shoulder plain", "₹1,741"), "abdomen": ("Abdomen", "₹3,014")}
MRI = re.compile(r"m\s*r\s*i|एम\s*आर\s*आई", re.I)


def lookup(req, result, district):
    q = req.query.lower()
    if (district or req.previous_district or "Bhopal").lower() != "bhopal":
        return
    hi = req.locale == "hi"
    # Follow-up comparisons ("इन दोनों अस्पतालों में कौन सा सस्ता है?") belong to the conversation context, not a new search.
    if req.previous_hospitals and re.search(r"दोनों|इन में|इनमें|कौन सा|kaun sa|which of (these|them|the two)|both|compare|तुलना|dono", q):
        return
    named = [r for r in ROWS if re.search(r[3], q)]
    selected = [r for r in ROWS if "BPL-"+r[0].upper() in req.previous_hospitals]
    prior = req.previous_intent == "bhopal_directory"
    mri = bool(MRI.search(q))
    joint = (bool(re.search(r"\bknee\b|घुटन|ghutn|orthop",q)) or req.previous_specialty == "Orthopaedics" and bool(district)) and not mri
    if joint and not district and not named and not req.previous_district:
        return dict(action="clarify",approved_text="किस जिले में?" if hi else "Which district should I search?", context=dict(intent="specialty_navigation",specialty="Orthopaedics",district=None,hospitals=[],service=None,budget_cap_inr=None))
    fee = bool(re.search(r"cost|price|fee|charge|kitn|खर्च|कीमत|शुल्क|कितन", q))
    nearby = bool(re.search(r"near|पास|paas|najdik|nazdik|नज़दीक|नजदीक", q))
    search = bool(re.search(r"hospital|hospt|aspatal|अस्पताल|हॉस्पिटल", q))
    if not (joint or named or mri or nearby or search or (prior and (fee or selected)) or result.get("intent") == "provider_search"):
        return
    if not (joint or named or mri or nearby or search or fee or result.get("intent") == "provider_search"):
        return
    if not named and re.search(r"\ba\.?v\.? hospital|एवी अस्पताल", q):
        return dict(action="clarify",approved_text="AV अस्पताल का इलाका या पूरा नाम बताएं।" if hi else "I could not verify an AV Hospital in Bhopal. What is its locality or full name?")
    if prior and fee and req.previous_service == "MRI" and not re.search(r"cbc|opd|x.?ray|ct scan|blood",q):
        mri = True
    specific = bool(re.search(r"this|there|इस|यहाँ|यहां|isme|ismein", q))
    rows = named or (selected if (specific or mri or fee) and len(selected)==1 else ROWS)
    if specific and len(selected)!=1 and not named:
        return dict(action="clarify", approved_text="अस्पताल का नाम बताएं।" if hi else "Which hospital? Tap its name or say it aloud.")
    if joint:
        rows = [r for r in rows if r[0] == "bansal"]
    distances = req.distances_km
    if nearby and distances:
        rows = sorted(rows,key=lambda r: distances.get("BPL-"+r[0].upper(),float("inf")))
    cards, speech = [], []
    for key,name,area,_,source in rows:
        text = area
        links = [source]
        fees = []
        if joint:
            links.append("https://bansalhospital.com/departments/orthopedics/")
            text = "अस्थि रोग विभाग · शाहपुरा" if hi else "Orthopaedics · Shahpura"
        elif mri:
            if key=="jp":
                links.append(JP_RATES)
                fees = [dict(service=label,price=price+" (2025)") for label,price in JP.values()]
                scan = next((k for k in JP if k in q), None)
                scan = scan or next((v for k,v in {"ब्रेन":"brain","दिमाग":"brain","घुटने":"knee","कंधे":"shoulder","पेट":"abdomen"}.items() if k in q),None)
                if scan:
                    text = f"MRI · {JP[scan][0]} {JP[scan][1]} (जनवरी 2025)" if hi else f"MRI listed. {JP[scan][0]} {JP[scan][1]} in the January 2025 rate chart."
                else:
                    text = "MRI उपलब्ध सूची में है। जनवरी 2025: सादा ब्रेन ₹1,338, सादा घुटना ₹1,423।" if hi else "MRI listed. January 2025 rates include ₹1,338 for a plain brain scan and ₹1,423 for a plain knee scan."
            elif key=="hamidia":
                links.append("https://www.thehitavada.com/Encyc/2025/7/26/cm-yadav-inaugurates-ct-scan-mri-at-hamidia-hospital.html")
                text = "जुलाई 2025 में MRI सेवा शुरू हुई। शुल्क की पुष्टि उपलब्ध नहीं है।" if hi else "MRI service inaugurated in July 2025. Fee unconfirmed."
            elif key=="bansal":
                text = "MRI सूचीबद्ध है। इस स्कैन का निश्चित शुल्क प्रकाशित नहीं है।" if hi else "MRI listed. No scan-specific tariff in our source."
            elif key=="bmhrc":
                text = "MRI सूचीबद्ध है। शुल्क के लिए 0755-2742212 एक्सटेंशन 4002।" if hi else "MRI listed. For the fee call 0755-2742212, extension 4002."
            else:
                text = "MRI सेवा और शुल्क की पुष्टि उपलब्ध नहीं है।" if hi else "MRI service and fee unconfirmed."
        elif fee:
            text = "इस सेवा का शुल्क उपलब्ध नहीं है।" if hi else "No sourced fee for that service."
        if nearby and key in COORDS and "BPL-"+key.upper() in distances:
            text += f" · {distances["BPL-"+key.upper()]:.1f} km"
        cards.append(dict(id="BPL-"+key.upper(),name=name,address=area+", Bhopal",specialties=[],fees=fees,price=text,links=links))
        speech.append(name+", "+text)
    note = ""
    if nearby and not named:
        note = (("दूरी वाले अस्पताल पहले हैं।" if hi else "Mapped hospitals appear first by straight-line distance.") if any(c["id"] in distances for c in cards) else
                ("अपना इलाका बताएं या स्थान साझा करें।" if hi else "Tell me your Bhopal locality or use location to sort mapped hospitals."))
    return dict(action="directory",intent="bhopal_directory",approved_text=" ".join([note,*speech[:3]]).strip(),
                resolved_specialty="Orthopaedics" if joint else None,hospital_cards=cards,location_prompt=nearby, directory_note=note,
                context=dict(intent="bhopal_directory",district="Bhopal",hospitals=[c["id"] for c in cards[:5]],service="MRI" if mri else None,specialty=None,budget_cap_inr=None))
