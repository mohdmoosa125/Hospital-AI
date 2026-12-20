"""Zero-retention, in-memory Medical Bill Analyzer for Aarogyam.

Privacy & safety invariants:
- Never writes uploaded images or bill text to disk, database, or logs.
- Never transmits documents to external OCR or AI APIs.
- Redacts Aadhaar-like, phone, email, and ABHA-like strings before processing output.
- Uses neutral, non-accusatory phrasing ('worth asking billing desk') — NEVER labels
  any provider fraudulent.
- Uses real local Tesseract OCR when available on the host; otherwise honestly
  reports ocr_engine_available=False for image uploads while still parsing pasted
  text, .txt, .csv, and clearly labelled synthetic sample bills.
"""

from __future__ import annotations

import io
import re
import shutil
from typing import Any

from rapidfuzz import fuzz

from app.estimator import _extract_bounds, format_inr, format_interval

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None  # type: ignore[assignment]

# Clearly labelled [SYNTHETIC] sample bills for safe testing & demos
SYNTHETIC_BILL_SAMPLES: list[dict[str, Any]] = [
    {
        "id": "SYNTH-DUP-ARITH",
        "title_en": "[SYNTHETIC] Outpatient Bill — Duplicate & Subtotal Check",
        "title_hi": "[कृत्रिम नमूना] ओपीडी बिल — डुप्लिकेट और जोड़ जाँच",
        "district": "Bhopal",
        "stated_subtotal": 1700.0,
        "stated_tax": 0.0,
        "stated_discount": 0.0,
        "stated_total": 1850.0,
        "text": (
            "SYNTHETIC DEMO HOSPITAL — NOT A REAL BILL\n"
            "General Consultation (OPD) | 1 | 500 | 500\n"
            "Complete Blood Count (CBC) | 1 | 350 | 350\n"
            "Complete Blood Count (CBC) | 1 | 350 | 350\n"
            "Electrocardiogram (ECG) | 1 | 500 | 500\n"
            "Subtotal: 1700\n"
            "Total Payable: 1850"
        ),
    },
    {
        "id": "SYNTH-MISC-BENCH",
        "title_en": "[SYNTHETIC] Diagnostics & Misc Extras — Benchmark Check",
        "title_hi": "[कृत्रिम नमूना] जाँच और अस्पष्ट शुल्क — बेंचमार्क जाँच",
        "district": "Bhopal",
        "stated_subtotal": 2950.0,
        "stated_tax": 0.0,
        "stated_discount": 0.0,
        "stated_total": 2950.0,
        "text": (
            "SYNTHETIC DEMO CLINIC — NOT A REAL BILL\n"
            "Complete Blood Count (CBC) | 1 | 950 | 950\n"
            "Chest X-ray PA | 1 | 900 | 900\n"
            "Misc consumables | 1 | 650 | 650\n"
            "Admin handling fee | 1 | 450 | 450\n"
            "Subtotal: 2950\n"
            "Total Payable: 2950"
        ),
    },
    {
        "id": "SYNTH-CLEAN",
        "title_en": "[SYNTHETIC] Balanced Outpatient Bill — No Issues Flagged",
        "title_hi": "[कृत्रिम नमूना] संतुलित ओपीडी बिल — कोई अंतर नहीं",
        "district": "Bhopal",
        "stated_subtotal": 1000.0,
        "stated_tax": 0.0,
        "stated_discount": 0.0,
        "stated_total": 1000.0,
        "text": (
            "SYNTHETIC DEMO CLINIC — NOT A REAL BILL\n"
            "OPD Consultation | 1 | 450 | 450\n"
            "CBC test | 1 | 300 | 300\n"
            "ECG | 1 | 250 | 250\n"
            "Subtotal: 1000\n"
            "Total Payable: 1000"
        ),
    },
]

# Keywords mapping generic unexplained billing items
UNEXPLAINED_KEYWORDS = (
    "misc",
    "miscellaneous",
    "other charge",
    "other fee",
    "sundries",
    "consumable",
    "admin fee",
    "administrative",
    "handling fee",
    "service charge",
    "package extra",
    "general extra",
    "unlisted",
    "अन्य शुल्क",
    "विविध",
)

# Normalize common bill item descriptions to Aarogyam canonical service_keys
SERVICE_ALIASES: dict[str, tuple[str, ...]] = {
    "CBC": ("complete blood count", "cbc", "hemogram", "पूर्ण रक्त गणना"),
    "ECG": ("electrocardiogram", "ecg", "ekg", "ईसीजी"),
    "XR_CHEST_PA": ("chest x-ray pa", "chest xray pa", "x-ray chest pa", "xr chest pa", "chest pa"),
    "OPD": ("general consultation", "opd consultation", "opd", "doctor consultation", "परामर्श"),
    "HBA1C": ("hba1c", "glycated haemoglobin", "glycated hemoglobin"),
    "LFT": ("liver function", "lft"),
    "KFT": ("kidney function", "kft", "rft"),
    "LIPID": ("lipid profile", "cholesterol panel"),
    "USG": ("ultrasound", "usg", "sonography"),
    "ECHO": ("echocardiogram", "2d echo", "echo"),
}

PII_PATTERNS = (
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),  # Aadhaar-like 12-digit
    re.compile(r"\b\d{2}-\d{4}-\d{4}-\d{4}\b"),      # ABHA-like 14-digit hyphenated
    re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),  # Indian mobile
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),  # email
)


def is_ocr_available() -> bool:
    return bool(Image is not None and pytesseract is not None and shutil.which("tesseract"))


def render_synthetic_bill_png(sample_id: str) -> bytes:
    """Render a clearly labelled [SYNTHETIC] sample bill as an in-memory PNG for OCR testing."""
    sample = next((s for s in SYNTHETIC_BILL_SAMPLES if s["id"] == sample_id), None)
    if sample is None:
        raise ValueError(f"Unknown sample_id: {sample_id}")
    if Image is None:
        raise RuntimeError("Pillow is required to render sample PNG images.")
    from PIL import ImageDraw

    lines = sample["text"].splitlines()
    width, height = 840, 120 + 38 * len(lines)
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, width, 56), fill=(16, 57, 84))
    draw.text((24, 20), f"AAROGYAM {sample['id']} - SYNTHETIC DEMO BILL", fill=(255, 255, 255))
    y = 82
    for ln in lines:
        draw.text((28, y), ln, fill=(20, 32, 44))
        y += 38
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def redact_pii(text: str) -> tuple[str, int]:
    count = 0
    out = text
    for pat in PII_PATTERNS:
        out, n = pat.subn("[REDACTED]", out)
        count += n
    return out, count


def _clean_num(raw: str) -> float | None:
    cleaned = re.sub(r"[^\d.]", "", raw or "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _normalize_service_key(desc: str) -> str | None:
    low = re.sub(r"\s+", " ", desc.lower()).strip()
    for sk, aliases in SERVICE_ALIASES.items():
        if any(a in low for a in aliases):
            return sk
    best_sk, best_score = None, 0
    for sk, aliases in SERVICE_ALIASES.items():
        for a in aliases:
            sc = fuzz.partial_ratio(a, low)
            if len(a) >= 4 and sc > best_score:
                best_sk, best_score = sk, sc
    return best_sk if best_score >= 88 else None


def extract_text_from_image_bytes(raw_bytes: bytes) -> str:
    if not is_ocr_available():
        raise RuntimeError(
            "Local Tesseract OCR binary is not installed on this host. "
            "Paste bill text, upload a .txt/.csv bill, or test a synthetic sample."
        )
    assert Image is not None and pytesseract is not None
    with Image.open(io.BytesIO(raw_bytes)) as img:
        gray = img.convert("L")
        text = pytesseract.image_to_string(gray, lang="eng")
    return text or ""


def parse_bill_text(raw_text: str) -> dict[str, Any]:
    """Extract structured line items + stated totals from OCR or pasted bill text."""
    redacted, redacted_count = redact_pii(raw_text)
    lines: list[dict[str, Any]] = []
    stated_subtotal: float | None = None
    stated_tax: float = 0.0
    stated_discount: float = 0.0
    stated_total: float | None = None

    for raw_line in redacted.splitlines():
        line = raw_line.strip()
        if not line or "SYNTHETIC DEMO" in line.upper() or "NOT A REAL BILL" in line.upper():
            continue

        low = line.lower()
        # Summary total lines
        m_num = re.search(r"([₹Rs.\s]*[\d,]+(?:\.\d{1,2})?)\s*$", line)
        if m_num:
            val = _clean_num(m_num.group(1))
            if val is not None:
                if re.search(r"\b(sub[\s-]?total|उप[\s-]?योग)\b", low):
                    stated_subtotal = val
                    continue
                if re.search(r"\b(gst|tax|cgst|sgst|कर)\b", low) and "|" not in line:
                    stated_tax += val
                    continue
                if re.search(r"\b(discount|less|छूट)\b", low) and "|" not in line:
                    stated_discount += val
                    continue
                if re.search(r"\b(grand\s+total|total\s+payable|net\s+payable|amount\s+payable|total\s+bill|total|कुल)\b", low) and "|" not in line:
                    stated_total = val
                    continue

        # Pipe/CSV/tab structured line: desc | qty | unit | total
        parts = [p.strip() for p in re.split(r"[|\t,]", line) if p.strip()]
        if len(parts) >= 4:
            qty = _clean_num(parts[-3])
            unit = _clean_num(parts[-2])
            tot = _clean_num(parts[-1])
            desc = " ".join(parts[:-3]).strip()
            if desc and qty is not None and unit is not None and tot is not None and qty > 0:
                lines.append({
                    "description": desc[:120],
                    "qty": qty,
                    "unit_price": unit,
                    "line_total": tot,
                    "service_key": _normalize_service_key(desc),
                })
                continue

        # Free-form OCR fallback: "Description 1 350 350" or "Description Rs 500"
        m_full = re.match(r"^(.+?)\s+(\d+(?:\.\d+)?)\s+[₹Rs.]*\s*([\d,]+(?:\.\d{1,2})?)\s+[₹Rs.]*\s*([\d,]+(?:\.\d{1,2})?)$", line)
        if m_full:
            desc = m_full.group(1).strip()
            qty = _clean_num(m_full.group(2))
            unit = _clean_num(m_full.group(3))
            tot = _clean_num(m_full.group(4))
            if desc and qty and unit is not None and tot is not None:
                lines.append({
                    "description": desc[:120],
                    "qty": qty,
                    "unit_price": unit,
                    "line_total": tot,
                    "service_key": _normalize_service_key(desc),
                })
                continue

        m_simple = re.match(r"^([A-Za-z\u0900-\u097F].+?)\s+[₹Rs.:-]+\s*([\d,]+(?:\.\d{1,2})?)$", line)
        if m_simple:
            desc = m_simple.group(1).strip()
            tot = _clean_num(m_simple.group(2))
            if desc and tot is not None and tot > 0:
                lines.append({
                    "description": desc[:120],
                    "qty": 1.0,
                    "unit_price": tot,
                    "line_total": tot,
                    "service_key": _normalize_service_key(desc),
                })

    return {
        "items": lines,
        "stated_subtotal": stated_subtotal,
        "stated_tax": stated_tax,
        "stated_discount": stated_discount,
        "stated_total": stated_total,
        "redacted_pii_count": redacted_count,
    }


def analyze_bill_text(
    raw_text: str,
    prices: list[dict[str, Any]],
    *,
    district: str = "Bhopal",
    engine: str = "text_parser",
    is_synthetic: bool = False,
) -> dict[str, Any]:
    """Run non-accusatory bill consistency & benchmark checks strictly in memory."""
    parsed = parse_bill_text(raw_text)
    items = parsed["items"]
    flags: list[dict[str, Any]] = []

    # Build district-scoped comparable published benchmark map (NEVER leak Bhopal benchmarks elsewhere!)
    bench_map: dict[str, dict[str, Any]] = {}
    for p in prices:
        if (p.get("district") or "").lower() != district.lower():
            continue
        if p.get("use_scope") not in ("city_scenario", "provider_scenario"):
            continue
        sk = p.get("service_key")
        mn, mx, _ = _extract_bounds(p)
        if not sk or mn is None or mx is None:
            continue
        existing = bench_map.get(sk)
        if not existing:
            bench_map[sk] = {
                "min": mn,
                "max": mx,
                "scope": p["use_scope"],
                "source_url": p.get("source_url"),
                "source_date": p.get("source_date"),
            }
        else:
            existing["min"] = min(existing["min"], mn)
            existing["max"] = max(existing["max"], mx)

    computed_sum = 0.0
    seen_items: dict[str, list[int]] = {}

    for idx, item in enumerate(items):
        computed_sum += item["line_total"]
        key = item["service_key"] or re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", item["description"].lower()).strip()
        seen_items.setdefault(key, []).append(idx)

        # 1. Line arithmetic check (qty * unit_price == line_total)
        expected_line = round(item["qty"] * item["unit_price"], 2)
        if abs(expected_line - item["line_total"]) > 1.0:
            flags.append({
                "type": "arithmetic_mismatch",
                "severity": "warn",
                "item": item["description"],
                "message_en": (
                    f"Line total {format_inr(item['line_total'])} differs from "
                    f"{item['qty']:g} × {format_inr(item['unit_price'])} = {format_inr(expected_line)}. "
                    "Worth asking the billing desk to re-check."
                ),
                "message_hi": (
                    f"पंक्ति योग {format_inr(item['line_total'])}, गणना "
                    f"{item['qty']:g} × {format_inr(item['unit_price'])} = {format_inr(expected_line)} से भिन्न है। "
                    "बिलिंग डेस्क से पुनः जांच करवाएं।"
                ),
            })

        # 2. Unexplained / generic label check
        low_desc = item["description"].lower()
        if any(k in low_desc for k in UNEXPLAINED_KEYWORDS):
            flags.append({
                "type": "unexplained_expense",
                "severity": "info",
                "item": item["description"],
                "message_en": (
                    f"'{item['description']}' ({format_inr(item['line_total'])}) uses a generic label. "
                    "Ask for an itemized breakdown of supplies or services included."
                ),
                "message_hi": (
                    f"'{item['description']}' ({format_inr(item['line_total'])}) एक सामान्य श्रेणी है। "
                    "इसमें शामिल दवाइयों/सामग्री का विस्तृत विवरण मांगें।"
                ),
            })

        # 3. Same-district published benchmark comparison (never calling fraud!)
        sk = item["service_key"]
        if sk and sk in bench_map:
            b = bench_map[sk]
            item["benchmark_display"] = format_interval(b["min"], b["max"])
            item["benchmark_source_url"] = b["source_url"]
            if item["unit_price"] > b["max"] * 1.15:
                diff = item["unit_price"] - b["max"]
                flags.append({
                    "type": "benchmark_diff",
                    "severity": "info",
                    "item": item["description"],
                    "message_en": (
                        f"Unit charge {format_inr(item['unit_price'])} is {format_inr(diff)} above the published "
                        f"{district} range ({format_interval(b['min'], b['max'])}). Different room classes, urgent slots, "
                        "or bundled items can explain higher fees — ask what is included."
                    ),
                    "message_hi": (
                        f"इकाई शुल्क {format_inr(item['unit_price'])}, प्रकाशित {district} रेंज "
                        f"({format_interval(b['min'], b['max'])}) से {format_inr(diff)} अधिक है। "
                        "कमरे की श्रेणी या अतिरिक्त सेवाओं के कारण अंतर हो सकता है — विवरण पूछें।"
                    ),
                    "source_url": b["source_url"],
                })

    # 4. Possible duplicate charges
    for key, idxs in seen_items.items():
        if len(idxs) > 1:
            sample_name = items[idxs[0]]["description"]
            flags.append({
                "type": "possible_duplicate",
                "severity": "warn",
                "item": sample_name,
                "message_en": (
                    f"'{sample_name}' appears {len(idxs)} times on this bill. "
                    "Repeat tests on the same day can be valid if clinically ordered — worth confirming with the billing desk."
                ),
                "message_hi": (
                    f"'{sample_name}' इस बिल में {len(idxs)} बार दर्ज है। "
                    "चिकित्सकीय आवश्यकता पर दोबारा जाँच संभव है — बिलिंग डेस्क से पुष्टि करें।"
                ),
            })

    # 5. Stated subtotal & grand total arithmetic checks
    st_sub = parsed["stated_subtotal"]
    if st_sub is not None and abs(computed_sum - st_sub) > 1.0:
        flags.append({
            "type": "arithmetic_mismatch",
            "severity": "warn",
            "item": "Subtotal",
            "message_en": (
                f"Stated subtotal {format_inr(st_sub)} differs from sum of line items {format_inr(computed_sum)}."
            ),
            "message_hi": (
                f"दर्ज उप-योग {format_inr(st_sub)}, सभी मदों के जोड़ {format_inr(computed_sum)} से भिन्न है।"
            ),
        })

    expected_grand = (st_sub if st_sub is not None else computed_sum) + parsed["stated_tax"] - parsed["stated_discount"]
    st_tot = parsed["stated_total"]
    if st_tot is not None and abs(expected_grand - st_tot) > 1.0:
        flags.append({
            "type": "arithmetic_mismatch",
            "severity": "warn",
            "item": "Grand Total",
            "message_en": (
                f"Stated payable total {format_inr(st_tot)} differs from calculated {format_inr(expected_grand)} "
                "(subtotal + tax − discount). Ask the billing desk for clarification."
            ),
            "message_hi": (
                f"दर्ज कुल राशि {format_inr(st_tot)}, गणना {format_inr(expected_grand)} "
                "(उप-योग + कर − छूट) से भिन्न है। बिलिंग डेस्क से स्पष्टीकरण लें।"
            ),
        })

    return {
        "engine_used": engine,
        "ocr_engine_available": is_ocr_available(),
        "is_synthetic_sample": is_synthetic,
        "district": district,
        "item_count": len(items),
        "items": items,
        "computed_sum": round(computed_sum, 2),
        "computed_sum_display": format_inr(computed_sum),
        "stated_subtotal": st_sub,
        "stated_tax": parsed["stated_tax"],
        "stated_discount": parsed["stated_discount"],
        "stated_total": st_tot,
        "stated_total_display": format_inr(st_tot) if st_tot is not None else None,
        "redacted_pii_count": parsed["redacted_pii_count"],
        "flags": flags,
        "flag_count": len(flags),
        "retention_note_en": "Processed strictly in memory. Uploaded documents and extracted text are NOT saved, logged, or sent externally.",
        "retention_note_hi": "पूरी जांच केवल मेमोरी में होती है। अपलोड किए गए दस्तावेज़ और पाठ कहीं भी सहेजे, लॉग या बाहर भेजे नहीं जाते।",
        "disclaimer_en": (
            "Informational consistency check only — never alleges wrongdoing or fraud. "
            "Always confirm legitimate medical reasons, room-class rules, and taxes with the billing desk."
        ),
        "disclaimer_hi": (
            "यह केवल जानकारी के लिए संगति जांच है — किसी भी संस्थान पर धोखाधड़ी का आरोप नहीं। "
            "वैध चिकित्सकीय कारण, कमरे के नियम और कर हमेशा बिलिंग डेस्क से स्पष्ट करें।"
        ),
    }
