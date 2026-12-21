"""Unit tests for Scraper regex extraction, cleaning, validation, dedup, quality scoring, and pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from Scraper.cleaning import (
    clean_text,
    detect_script_language,
    extract_entities,
    normalize_date_iso,
    normalize_inr,
    normalize_phone,
)
from Scraper.downloader import DownloadManager
from Scraper.scrapers import discover_pdf_links, extract_visible_text_from_html, parse_sitemap_xml
from Scraper.validation import (
    DuplicateDetector,
    ValidationPipeline,
    compute_quality_score,
    validate_source_metadata,
)


def test_regex_and_entity_extraction():
    sample = """
    1. DEPARTMENT OF CARDIOLOGY
    AIIMS Bhopal Hospital, Saket Nagar, Bhopal 462020
    Helpline: 0755-2672317 | Mobile: +91 9876543210 | Email: info@aiimsbhopal.edu.in
    Website: https://aiimsbhopal.edu.in/patientCare
    Published Date: 15/01/2025 | Ref: PMJAY-HBP2022
    MRI Brain Plain: ₹1,338 | Ward Package: Rs. 5,000 - Rs. 12,500
    Includes General Ward, Semi-Private Room, and ICU availability.
    Common tests: Complete Blood Count (CBC), Chest X-ray PA, ECG.
    Procedures: Cataract surgery, Appendectomy.
    """
    ents = extract_entities(sample)
    assert "462020" in ents["pin_codes"]
    assert any("info@aiimsbhopal.edu.in" == e for e in ents["emails"])
    assert any("aiimsbhopal.edu.in" in u for u in ents["urls"])
    assert 1338.0 in ents["currency_inr_values"]
    assert {"min": 5000.0, "max": 12500.0, "currency": "INR"} in ents["price_ranges"]
    assert "2025-01-15" in ents["dates"]
    assert any("mri" in t.lower() for t in ents["diagnostic_tests"])
    assert any("cbc" in t.lower() for t in ents["diagnostic_tests"])
    assert any("cataract" in p.lower() for p in ents["procedures"])
    assert any("icu" in r.lower() for r in ents["room_categories"])
    assert any("cardiology" in s.lower() for s in ents["specialties"])
    assert any("pmjay" in d.lower() for d in ents["document_ids"])


def test_normalization_and_language_detection():
    assert normalize_inr("₹1,25,000.50") == 125000.50
    assert normalize_phone("+91 98765-43210") == "9876543210"
    assert normalize_date_iso("05/03/2026") == "2026-03-05"
    assert clean_text("Hospi-\ntal   charge\r\n\r\n\r\nRs. 500") == "Hospital charge\n\nRs. 500"
    assert detect_script_language("Indore mein MRI karwane ka kharcha kitna hai?") == "hinglish"
    assert detect_script_language("इंदौर में एमआरआई जांच का शुल्क कितना है?") == "hi"
    assert detect_script_language("Hospital tariff schedule for diagnostic procedures.") == "en"


def test_pdf_and_sitemap_discovery():
    html = '<a href="/docs/tariff.pdf">Tariff</a><a href="https://other.org/x.pdf">Ext</a>'
    assert discover_pdf_links(html, "https://example.gov.in/page") == ["https://example.gov.in/docs/tariff.pdf"]
    text = extract_visible_text_from_html("<style>.a{}</style><h1>Rates</h1><p>CBC ₹300</p>")
    assert "Rates" in text and "CBC ₹300" in text and ".a{}" not in text
    sitemap = "<urlset><url><loc>https://example.gov.in/tariff.pdf</loc></url><url><loc>https://example.gov.in/news</loc></url></urlset>"
    assert parse_sitemap_xml(sitemap, include_keywords=("tariff",)) == ["https://example.gov.in/tariff.pdf"]


def test_duplicate_detector_and_quality_scoring():
    dd = DuplicateDetector(similarity_threshold=0.85)
    assert dd.check_and_register("d1", "aaa", "hospital tariff schedule for mri and cbc tests in bhopal madhya pradesh")[0] is False
    dup_exact = dd.check_and_register("d2", "aaa", "other text")
    assert dup_exact == (True, "exact_sha256", "d1")
    dup_near = dd.check_and_register("d3", "bbb", "hospital tariff schedule for mri and cbc tests in bhopal madhya pradesh")
    assert dup_near[0] is True and dup_near[1] == "near_duplicate_text"

    good = compute_quality_score(
        text="Official hospital tariff schedule for MRI, CBC, OPD, ICU room charges under PM-JAY Ayushman scheme in Bhopal Madhya Pradesh. " * 6,
        page_count=1,
        readable_ratio=0.98,
        source_authority=0.95,
        metadata_completeness=1.0,
    )
    assert good["decision"] == "approved" and good["score"] >= 65.0

    bad = compute_quality_score(
        text="",
        page_count=1,
        readable_ratio=0.0,
        source_authority=0.5,
        metadata_completeness=0.3,
        ocr_required=True,
        ocr_processed=False,
    )
    assert bad["decision"] == "quarantine"


def test_source_validation_and_full_pipeline_separation(tmp_path: Path):
    assert validate_source_metadata({"source_url": "https://mohfw.gov.in/", "organization": "MoHFW", "license_status": "public_government"})["valid"] is True
    assert validate_source_metadata({"source_url": "", "organization": ""})["valid"] is False

    raw = tmp_path / "raw_data"
    final = tmp_path / "final"
    rej = tmp_path / "rejected"
    quar = tmp_path / "quarantine"
    rep = tmp_path / "reports"

    dm = DownloadManager(raw)
    good_html = tmp_path / "good.html"
    good_html.write_text(
        "<html><head><title>PM-JAY Guidelines</title></head><body><h1>Ayushman Bharat PM-JAY</h1>"
        + "<p>Hospital empanelment, tariff schedule, MRI, CBC diagnostic test, OPD, IPD, ICU room charges in Bhopal Madhya Pradesh. Official MoHFW NHA clinical health insurance scheme guideline.</p>" * 4
        + "</body></html>",
        encoding="utf-8",
    )
    dm.register_local_file(
        good_html,
        source_meta={
            "source_name": "PM-JAY Test",
            "organization": "NHA",
            "category": "government",
            "source_url": "https://pmjay.gov.in/",
            "license_status": "public_government",
            "authority_score": 0.98,
            "language": "en",
        },
    )

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"NOT A REAL PDF FILE")
    dm.register_local_file(
        corrupt_pdf,
        source_meta={
            "source_name": "Corrupt PDF",
            "organization": "Test",
            "category": "hospitals",
            "source_url": "https://example.org/bad.pdf",
            "license_status": "official_public_reference",
        },
    )

    # Empty file
    empty_file = raw / "html" / "empty.html"
    empty_file.write_bytes(b"")

    pipe = ValidationPipeline(raw_root=raw, final_root=final, rejected_root=rej, quarantine_root=quar, reports_root=rep)
    report = pipe.run_all()
    assert report["approved_count"] == 1
    assert report["rejected_count"] == 2
    assert len(list((final / "government").glob("*.html"))) == 1
    assert len(list((final / "extracted_text").glob("*.json"))) == 1
    assert (rep / "validation_report.json").is_file()
    saved = json.loads((rep / "validation_report.json").read_text(encoding="utf-8"))
    assert saved["approved_count"] == 1
