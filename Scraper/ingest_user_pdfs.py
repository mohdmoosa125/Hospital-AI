"""Ingest user-supplied healthcare PDFs: extract, parse, validate, dedupe, publish.

Usage:
    python -m Scraper.ingest_user_pdfs <folder-with-pdfs>

Handles three known document types (detected from text, not file name):
  * CGHS rate circular (Annexure I, Tier X/Y/Z x Non-NABH/NABH/Super Speciality)
  * AIIMS Bhopal rate list
  * Bhopal hospital directory sheets (and a "merged" copy of them)

Outputs:
  data/reference/cghs_rates.json            structured CGHS rates + rules + validation flags
  data/reference/aiims_bhopal_rates.json    structured AIIMS Bhopal charges
  data/reference/bhopal_user_supplied.json  hospital facts compared against HOSPITALS.json,
                                            disease records (unverified, never ranked)
  data/final/metadata|extracted_text        approved RAG documents (deduplicated by page hash)
  Scraper/reports/user_supplied_validation.json
Raw copies go to Scraper/raw_data/user_supplied/ (gitignored).
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "data" / "reference"
FINAL_META = ROOT / "data" / "final" / "metadata"
FINAL_TEXT = ROOT / "data" / "final" / "extracted_text"
RAW_DIR = ROOT / "Scraper" / "raw_data" / "user_supplied"
REPORT = ROOT / "Scraper" / "reports" / "user_supplied_validation.json"
NOW = datetime.now(timezone.utc).isoformat()


def _norm(t: str) -> str:
    return " ".join(t.split())


def page_hash(t: str) -> str:
    return hashlib.sha1(_norm(t).lower().encode("utf-8")).hexdigest()


def extract(pdf: Path) -> list[str]:
    with pdfplumber.open(pdf) as doc:
        return [(p.extract_text() or "") for p in doc.pages]


def near(a: float, b: float) -> bool:
    return abs(a - b) <= max(2.0, 0.011 * b)


# ---------------------------------------------------------------- CGHS
_NUM = r"(\d[\d,]*(?:\.\d+)?|NA|N\.A\.?|-)"
_ROW = re.compile(r"^(?:(.*)\s+)?" + _NUM + r"\s+" + _NUM + r"\s+" + _NUM + r"\s+([A-Za-z].+)$")
_START = re.compile(r"^(\d{1,4}) ([A-Z]{2}\d{3})\b ?(.*)$")
_SKIP = re.compile(
    r"^(===PAGE|5-16/CGHS|Rates for|Sr\. CGHS|CGHS TREATMENT|CGHS$|No\.? Code|Code$|\d{1,3}$|"
    r"NABH$|NABH Speciality$|Non-?$|Super$|Classification$|Speciality$)"
)


def _num(v: str):
    v = v.replace(",", "")
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return None


def _cghs_table_rows(pdf_path: Path, pages: list[str]) -> list[dict]:
    """Row-accurate parse using the PDF's ruled table cells (keeps multi-line names whole)."""
    rows: list[dict] = []
    tier = None
    with pdfplumber.open(pdf_path) as doc:
        for pno, page in enumerate(doc.pages):
            m = re.search(r"CGHS rates for Tier (III|II|I)\b", pages[pno])
            if m:
                tier = {"I": "X", "II": "Y", "III": "Z"}[m.group(1)]
            if tier is None:
                continue
            if re.search(r"^Annexure", pages[pno], re.M | re.I) and not m:
                tier = None
                continue
            for table in page.extract_tables():
                for r in table:
                    cells = [" ".join((c or "").split()) for c in r]
                    code_i = next((i for i, c in enumerate(cells) if re.fullmatch(r"[A-Z]{2}\d{3}", c)), None)
                    if code_i is None:
                        # Continuation of a row split across pages: description only.
                        text = " ".join(c for c in cells if c and not re.fullmatch(r"[\d,.]+", c))
                        if rows and not rows[-1]["name"] and text and not re.search(r"CGHS|Speciality|NABH", text):
                            rows[-1]["name"] = text
                        continue
                    rest = cells[code_i + 1:]
                    nums = [i for i, c in enumerate(rest) if re.fullmatch(r"\d[\d,]*(\.\d+)?", c)]
                    if len(nums) < 3:
                        continue
                    n0 = nums[0]
                    rows.append({"tier": tier, "code": cells[code_i], "name": " ".join(rest[:n0]).strip(),
                                 "non_nabh": _num(rest[n0]), "nabh": _num(rest[nums[1]]),
                                 "super_speciality": _num(rest[nums[2]]),
                                 "category": " ".join(rest[nums[2] + 1:]).strip()})
    return rows


def parse_cghs(pages: list[str], pdf_path: Path | None = None) -> tuple[list[dict], dict]:
    if pdf_path is not None:
        trows = _cghs_table_rows(pdf_path, pages)
        line_items, line_rep = _parse_cghs_lines(pages)
        if len(trows) >= 0.95 * line_rep["rows_parsed"]:
            return _build_cghs(trows, [], method="pdf_table_cells", line_fallback=line_items)
        return line_items, line_rep
    return _parse_cghs_lines(pages)


def _parse_cghs_lines(pages: list[str]) -> tuple[list[dict], dict]:
    tier = None
    raw: list[dict] = []
    cur = None
    for ln in "\n".join(pages).splitlines():
        m = re.search(r"CGHS rates for Tier (III|II|I)\b", ln)
        if m:
            tier = {"I": "X", "II": "Y", "III": "Z"}[m.group(1)]
            continue
        if tier is None:
            continue
        if re.match(r"^Annexure", ln, re.I):
            tier, cur = None, None
            continue
        s = _START.match(ln)
        if s:
            cur = {"tier": tier, "code": s.group(2), "raw": s.group(3)}
            raw.append(cur)
            continue
        if cur and not _SKIP.match(ln.strip()):
            cur["raw"] += " " + ln.strip()

    rows, unparsed = [], []
    for r in raw:
        m = _ROW.match(r["raw"])
        if not m:
            unparsed.append(f'{r["tier"]} {r["code"]}')
            continue
        rows.append({"tier": r["tier"], "code": r["code"], "name": (m.group(1) or "").strip(),
                     "non_nabh": _num(m.group(2)), "nabh": _num(m.group(3)),
                     "super_speciality": _num(m.group(4)), "category": m.group(5).strip()})

    # Wrapped descriptions sometimes land around the category text: split them back out.
    cc = collections.Counter(r["category"] for r in rows)
    canon = sorted([k for k, v in cc.items() if v >= 5 and not re.match(r"^\d", k)], key=len, reverse=True)

    def fix(cat: str):
        cat = re.sub(r"\s+[A-C]\) Rate list.*$", "", cat)
        if cat in canon:
            return cat, ""
        lead = ""
        m = re.match(r"^(\d[\d,]*)\s+(.*)$", cat)
        if m:
            lead, cat = m.group(1), m.group(2)
        if cat in canon:
            return cat, lead
        for k in canon:
            w = k.split(" ")
            for n in range(len(w) + 1):
                h, tl = " ".join(w[:n]), " ".join(w[n:])
                if cat.startswith(h) and cat.endswith(tl) and len(cat) >= len(k):
                    return k, (lead + " " + cat[len(h):len(cat) - len(tl)].strip()).strip()
        return cat, lead

    for r in rows:
        k, extra = fix(r["category"])
        r["category"], r["name"] = k, (r["name"] + " " + extra).strip()
    return _build_cghs(rows, unparsed, method="text_lines")


def _build_cghs(rows: list[dict], unparsed: list[str], method: str, line_fallback: list[dict] | None = None) -> tuple[list[dict], dict]:
    if line_fallback:
        # Category text from the line parser is normalised; names from table cells are complete.
        cat_by = {i["code"]: i["category"] for i in line_fallback}
        for r in rows:
            if r["code"] in cat_by:
                r["category"] = cat_by[r["code"]]
    names = {}
    for r in rows:
        if r["name"]:
            names.setdefault(r["code"], r["name"])
    split_rows = [f'{r["tier"]} {r["code"]}' for r in rows if not r["name"]]
    for r in rows:
        if not r["name"]:
            r["name"] = names.get(r["code"], "")

    by = collections.defaultdict(dict)
    dup_rows = 0
    for r in rows:
        if r["tier"] in by[r["code"]]:
            dup_rows += 1
            continue
        by[r["code"]][r["tier"]] = r

    items, flagged, flat = [], 0, 0
    for code, t in by.items():
        base = t.get("X") or next(iter(t.values()))
        rates = {tr: {"non_nabh": t[tr]["non_nabh"], "nabh": t[tr]["nabh"],
                      "super_speciality": t[tr]["super_speciality"]} for tr in ("X", "Y", "Z") if tr in t}
        item = {"code": code, "name": base["name"], "category": base["category"], "rates_inr": rates}
        vals = {v for r in rates.values() for v in r.values()}
        probs = []
        if None in vals:
            probs.append("non-numeric rate")
        elif len(vals) == 1:
            item["flat_rate"] = True
            flat += 1
        else:
            for tr, r in rates.items():
                n, a, s = r["non_nabh"], r["nabh"], r["super_speciality"]
                if not near(n, 0.85 * a) and not near(n, a):
                    probs.append(f"{tr}: Non-NABH {n} is not 85% of NABH {a}")
                if not (near(s, a) or near(s, 1.15 * a)):
                    probs.append(f"{tr}: Super Speciality {s} is not NABH or NABH+15%")
            x = rates.get("X")
            for tr, f in (("Y", 0.9), ("Z", 0.8)):
                if x and tr in rates and not near(rates[tr]["nabh"], f * x["nabh"]) and not near(rates[tr]["nabh"], x["nabh"]):
                    probs.append(f"{tr}: NABH {rates[tr]['nabh']} is not {int(f * 100)}% of Tier X {x['nabh']}")
        if len(rates) != 3:
            probs.append("missing tier")
        if probs:
            item["validation_flags"] = probs
            flagged += 1
        items.append(item)

    report = {"parse_method": method, "rows_parsed": len(rows), "rows_unparsed": unparsed, "unique_codes": len(items),
              "duplicate_rows_removed": dup_rows, "rows_with_description_on_other_line": split_rows,
              "flat_rate_items": flat, "items_failing_consistency_rules": flagged,
              "categories": len({i["category"] for i in items})}
    return items, report


CGHS_RULES = {
    "source": "CGHS Office Memorandum No. 5-16/CGHS(HQ)/HEC/2024 dated 03.10.2025, effective 13.10.2025",
    "base_ward": "semi-private",
    "ward_adjustment": {"general": -0.05, "semi_private": 0.0, "private": 0.05},
    "accreditation": "Non-NABH = NABH - 15%; Super Speciality = NABH + 15% (where applicable)",
    "city_tiers": "Y (Tier II) = X - 10%; Z (Tier III) = X - 20%",
    "multiple_surgeries_same_session": [1.0, 0.5, 0.25],
    "bilateral_second_side": 0.5,
    "procedure_within_package_period": 0.75,
    "room_rent_per_day_inr": {"general": 1500, "semi_private": 3000, "private": 4500, "day_care": 1500},
    "icu_per_day_inr": 5400,
    "city_tier_examples": {"Bhopal": "Y", "Indore": "Y", "Jabalpur": "Y", "Gwalior": "Y"},
    "note": "Government reimbursement ceilings for CGHS beneficiaries at empanelled HCOs. "
            "Not a quote for any hospital and not a market price.",
}


# ---------------------------------------------------------------- AIIMS
_PRICE = r"(?:Rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:/-)?"


def parse_aiims(pages: list[str]) -> tuple[list[dict], dict]:
    sec, sub, items = "General", "", []
    for pno, text in enumerate(pages, 1):
        for ln in text.splitlines():
            s = ln.strip().replace("&amp;", "&").replace("&amp", "&")
            if not s or set(s) <= set("*-_ ") or "Click Here" in s:
                continue
            if re.fullmatch(r"[A-Z][A-Z &/().,'-]{3,}", s) and not re.search(r"\d", s):
                sec, sub = s.title(), ""
                continue
            m = re.match(r"^(.+?)\s*:\s*" + _PRICE + r"$", s) or \
                re.match(r"^(.+?[A-Za-z)\]])\s+" + _PRICE + r"((?:\s+" + _PRICE + r")*)$", s)
            if m:
                name = m.group(1).strip(" :-")
                extra = m.group(3) if (m.lastindex or 0) >= 3 else ""
                vals = [float(v.replace(",", "")) for v in [m.group(2)] + re.findall(r"(\d[\d,]*(?:\.\d+)?)", extra or "")]
                if len(name) >= 3 and not re.fullmatch(r"[\d. ]+", name):
                    items.append({"section": sec, "subsection": sub, "name": name, "prices_inr": vals, "page": pno})
                continue
            if not re.search(r"\d", s) and len(s) < 60 and s[:1].isupper():
                sub = s
    # Same test listed in two sections at the same price = duplicate listing.
    merged: dict[tuple, dict] = {}
    for it in items:
        k = (re.sub(r"\W+", " ", it["name"].lower()).strip(), tuple(it["prices_inr"]))
        if k in merged:
            merged[k].setdefault("also_listed_in", []).append(it["section"])
        else:
            merged[k] = it
    uniq = list(merged.values())
    names = collections.defaultdict(list)
    for it in uniq:
        names[re.sub(r"\W+", " ", it["name"].lower()).strip()].append(it)
    conflicts = 0
    for group in names.values():
        if len(group) > 1:
            conflicts += 1
            for it in group:
                it["validation_flags"] = ["same item listed with a different price elsewhere in the rate list"]
    zero = 0
    for it in uniq:
        if any(p == 0 for p in it["prices_inr"]):
            zero += 1
            it.setdefault("validation_flags", []).append("price shown as 0 in source (free or not stated)")
    return uniq, {"items_parsed": len(items), "duplicate_listings_merged": len(items) - len(uniq),
                  "unique_items": len(uniq), "names_with_conflicting_prices": conflicts,
                  "zero_price_items": zero,
                  "sections": dict(collections.Counter(i["section"] for i in uniq))}


# ---------------------------------------------------------------- Bhopal directory
def compare_hospitals(info_text: str) -> list[dict]:
    hospitals = json.loads((ROOT / "data" / "HOSPITALS.json").read_text(encoding="utf-8"))
    digits = lambda s: set(re.findall(r"\d{7,}", re.sub(r"[\s-]", "", s or "")))  # noqa: E731
    supplied = {
        "Hamidia Hospital": {"match": "hamidia", "phones": "0755-2540590; 0755-4050000",
                             "pins": ["462001"], "website": "https://gmcbhopal.net"},
        "Jai Prakash Hospital": {"match": "jai prakash", "phones": "0755-2660248; 0755-2556812",
                                 "pins": ["462003", "462001"], "website": "http://www.jphospital.org"},
    }
    out = []
    for name, s in supplied.items():
        cat = next((h for h in hospitals if s["match"] in (h.get("hospital_name") or "").lower()), None)
        rec = {"name": name, "status": "unverified_user_supplied", "catalogue_id": (cat or {}).get("hospital_id"),
               "supplied": {"phones": s["phones"], "pin_codes": s["pins"], "website": s["website"]},
               "checks": []}
        if not cat:
            rec["checks"].append("not in HOSPITALS.json: kept as supplement only")
        else:
            cp, sp = {d[-7:] for d in digits(cat.get("phone"))}, {d[-7:] for d in digits(s["phones"])}
            rec["checks"].append(f"phones matching catalogue: {sorted(cp & sp) or 'none'}; "
                                 f"only in PDF: {sorted(sp - cp) or 'none'}; only in catalogue: {sorted(cp - sp) or 'none'}")
            cpin = re.findall(r"\b4\d{5}\b", cat.get("address") or "")
            if len(s["pins"]) > 1:
                rec["checks"].append(f"PDF gives conflicting PIN codes {s['pins']}; catalogue has {cpin or 'none'}")
            elif cpin and cpin[0] not in s["pins"]:
                rec["checks"].append(f"PIN differs: PDF {s['pins']} vs catalogue {cpin}")
            else:
                rec["checks"].append("PIN consistent with catalogue")
        if s["match"] == "hamidia":
            rec["published_opd_hours"] = _opd_hours(info_text)
        out.append(rec)
    return out


def _opd_hours(text: str) -> list[dict]:
    """Department OPD timings exactly as printed in the supplied sheet (not live availability)."""
    rows = []
    block = text.split("Department-wise OPD schedule", 1)[-1].split("Major diseases", 1)[0]
    for ln in block.splitlines():
        m = re.match(r"^(.+?)\s+((?:\d{1,2}:\d{2}\s*[ap]m.*)|(?:Monday.*)|(?:24 hours.*))$", ln.strip())
        if m and "Department" not in m.group(1):
            rows.append({"department": m.group(1).rstrip(","), "hours": m.group(2)})
    return rows


DISEASES = [
    {"disease": "Dengue", "reported_cases": 232, "period": "1 Jan-4 Dec 2026"},
    {"disease": "Chikungunya", "reported_cases": 32, "period": "1 Jan-4 Dec 2026"},
    {"disease": "Malaria", "reported_cases": 15, "period": "1 Jan-4 Dec 2026"},
    {"disease": "H1N1", "reported_cases": 82, "period": "up to 25 Oct 2026"},
]


# ---------------------------------------------------------------- RAG docs
def write_rag_doc(doc_id: str, title: str, pages: list[str], category: str, org: str, sha: str,
                  license_status: str, extra: dict | None = None) -> None:
    FINAL_META.mkdir(parents=True, exist_ok=True)
    FINAL_TEXT.mkdir(parents=True, exist_ok=True)
    meta = {"document_id": doc_id, "title": title, "category": category, "organization": org,
            "source_url": (extra or {}).pop("source_url", ""), "source_note": f"User-supplied PDF ({org})", "state": "Madhya Pradesh", "city": "Bhopal", "language": "en",
            "license_status": license_status, "downloaded_at": NOW, "validated_at": NOW, "sha256": sha,
            "file_kind": "pdf", "page_count": len(pages), "decision": "approved", "source": "user_supplied",
            **(extra or {})}
    (FINAL_META / f"{doc_id}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    text = {"document_id": doc_id, "title": title,
            "pages": [{"page_number": i, "text": t} for i, t in enumerate(pages, 1) if t.strip()]}
    (FINAL_TEXT / f"{doc_id}.json").write_text(json.dumps(text, ensure_ascii=False, indent=2), encoding="utf-8")


def cghs_rag_pages(items: list[dict], rule_pages: list[str]) -> list[str]:
    by_cat = collections.defaultdict(list)
    for it in items:
        y = it["rates_inr"].get("Y")
        if y:
            by_cat[it["category"]].append(
                f'{it["code"]} {it["name"]}: Bhopal/Tier II (Y) CGHS ceiling NABH Rs {y["nabh"]}, '
                f'Non-NABH Rs {y["non_nabh"]}, Super Speciality Rs {y["super_speciality"]}')
    pages = [p for p in rule_pages if p.strip()]
    for cat, lines in sorted(by_cat.items()):
        for i in range(0, len(lines), 40):
            pages.append(f"CGHS 2025 rates - {cat} (semi-private ward, Tier II city such as Bhopal)\n" + "\n".join(lines[i:i + 40]))
    return pages


# ---------------------------------------------------------------- main
def main(folder: str) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    REF_DIR.mkdir(parents=True, exist_ok=True)
    seen_pages: dict[str, str] = {}
    report: dict = {"generated_at": NOW, "files": [], "duplicates": []}
    docs = []
    for pdf in sorted(Path(folder).glob("*.pdf")):
        sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
        shutil.copy2(pdf, RAW_DIR / f"{sha[:12]}_{pdf.name.split('-', 1)[-1]}")
        pages = extract(pdf)
        full = "\n".join(pages)
        kind = ("cghs" if "CGHS rates for Tier" in full else
                "aiims" if "OUTPATIENT CHARGES" in full and "LABORATORY INVESTIGATIONS" in full else
                "bhopal_directory" if "Hamidia" in full else "unknown")
        docs.append({"file": pdf.name, "sha": sha, "pages": pages, "kind": kind, "path": pdf})
    # Directory files: larger first so a strict subset is recognised as the duplicate.
    docs.sort(key=lambda d: (d["kind"] != "bhopal_directory", -len(d["pages"])))
    results = {}
    for d in docs:
        hashes = [page_hash(p) for p in d["pages"]]
        dup_pages = [i + 1 for i, h in enumerate(hashes) if d["pages"][i].strip() and h in seen_pages]
        entry = {"file": d["file"], "kind": d["kind"], "pages": len(d["pages"]), "sha256": d["sha"],
                 "duplicate_pages": dup_pages}
        unique_pages = [p for i, p in enumerate(d["pages"]) if (i + 1) not in dup_pages]
        if dup_pages:
            report["duplicates"].append({"file": d["file"], "pages": dup_pages,
                                         "duplicate_of": sorted({seen_pages[hashes[i - 1]] for i in dup_pages})})
        if not any(p.strip() for p in unique_pages):
            entry["action"] = "rejected: every page duplicates an already ingested file"
            report["files"].append(entry)
            continue
        for i, h in enumerate(hashes):
            seen_pages.setdefault(h, d["file"])
        if d["kind"] == "cghs":
            items, rep = parse_cghs(d["pages"], pdf_path=d["path"])
            (REF_DIR / "cghs_rates.json").write_text(json.dumps(
                {"rules": CGHS_RULES, "source_file": d["file"], "sha256": d["sha"], "generated_at": NOW,
                 "validation": rep, "items": items}, ensure_ascii=False), encoding="utf-8")
            rules = [p for p in d["pages"][:4]]
            write_rag_doc("doc_usr_cghs_2025", "CGHS revised package rates 2025 (Tier II / Bhopal view)",
                          cghs_rag_pages(items, rules), "pricing", "Ministry of Health & Family Welfare (CGHS)",
                          d["sha"], "official_public_reference", {"authority_score": 0.97, "quality_score": 92, "source_url": "https://cghs.mohfw.gov.in"})
            entry.update(action="parsed + indexed", validation=rep)
            results["cghs"] = rep
        elif d["kind"] == "aiims":
            items, rep = parse_aiims(d["pages"])
            (REF_DIR / "aiims_bhopal_rates.json").write_text(json.dumps(
                {"source_file": d["file"], "sha256": d["sha"], "generated_at": NOW,
                 "note": "AIIMS Bhopal published charges. Undated in source; confirm current rates with AIIMS Bhopal.",
                 "validation": rep, "items": items}, ensure_ascii=False), encoding="utf-8")
            write_rag_doc("doc_usr_aiims_bhopal_rates", "AIIMS Bhopal rate list (outpatient, inpatient, investigations, procedures)",
                          d["pages"], "pricing", "AIIMS Bhopal", d["sha"], "official_public_reference",
                          {"authority_score": 0.95, "quality_score": 88, "source_url": "https://aiimsbhopal.edu.in"})
            entry.update(action="parsed + indexed", validation=rep)
            results["aiims"] = rep
        elif d["kind"] == "bhopal_directory":
            hosp = [p for p in unique_pages if "Disease Records" not in p]
            dis = [p for p in unique_pages if "Disease Records" in p]
            acts = []
            if hosp:
                write_rag_doc("doc_usr_bhopal_hamidia_jp", "Hamidia Hospital and Jai Prakash Hospital, Bhopal (user-supplied, unverified)",
                              hosp, "hospitals", "User supplied", d["sha"], "user_supplied_unverified",
                              {"verification": "unverified: confirm contact, PIN and OPD details with the hospital",
                               "authority_score": 0.6, "quality_score": 65})
                results["hospitals"] = compare_hospitals("\n".join(hosp))
                acts.append("hospital pages indexed (unverified) + compared with HOSPITALS.json")
            if dis:
                write_rag_doc("doc_usr_bhopal_disease_records", "Bhopal reported disease cases 2026 (user-supplied, unverified)",
                              dis, "government", "User supplied", d["sha"], "user_supplied_unverified",
                              {"verification": "unverified; cumulative periods differ, do not rank diseases by these figures",
                               "authority_score": 0.6, "quality_score": 60})
                results["diseases"] = True
                acts.append("disease-records page indexed separately (unverified)")
            entry["action"] = "; ".join(acts)
        else:
            entry["action"] = "rejected: unrecognised document type"
        report["files"].append(entry)

    (REF_DIR / "bhopal_user_supplied.json").write_text(json.dumps({
        "status": "unverified_user_supplied", "generated_at": NOW,
        "hospitals": results.get("hospitals", []),
        "disease_records": {"rows": DISEASES if results.get("diseases") else [],
                            "caveat": "Reported cases for different cumulative periods, not monthly totals. "
                                      "Not independently verified. Do not rank diseases by these figures."}},
        ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    r = main(sys.argv[1])
    for f in r["files"]:
        print(f'{f["kind"]:17} {f["pages"]:4}p  {f["action"]}')
    print("duplicates:", r["duplicates"])
