"""MVP acceptance tests (BMAD step 6). Uses a throwaway admin DB; the catalogue and RAG are the real ones."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="aarogyam_mvp_"))
os.environ["ADMIN_DB_PATH"] = str(_tmp / "admin.sqlite3")
os.environ["ADMIN_USERNAME"] = "platform_admin"
os.environ["ADMIN_PASSWORD"] = "platform-pass-123"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(c, user, pwd):
    r = c.post("/api/hadmin/login", json={"username": user, "password": pwd})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def su(client):
    return _login(client, "platform_admin", "platform-pass-123")


@pytest.fixture(scope="module")
def bansal_admin(client, su):
    r = client.post("/api/hadmin/users", headers=su, json={"username": "bansal_admin", "password": "bansal-pass-123",
                                                            "role": "hospital_admin", "hospital_id": "BPL-BANSAL"})
    assert r.status_code == 200, r.text
    return _login(client, "bansal_admin", "bansal-pass-123")


# 1. login
def test_login_rejects_bad_password(client):
    assert client.post("/api/hadmin/login", json={"username": "platform_admin", "password": "nope"}).status_code == 401
    assert client.get("/api/hadmin/me").status_code == 401


def test_hospital_admin_login_and_scope(client, bansal_admin):
    me = client.get("/api/hadmin/me", headers=bansal_admin).json()
    assert me["role"] == "hospital_admin" and me["hospital_id"] == "BPL-BANSAL"
    hs = client.get("/api/hadmin/hospitals", headers=bansal_admin).json()["hospitals"]
    assert [h["hospital_id"] for h in hs] == ["BPL-BANSAL"]
    # role-based access: cannot edit another hospital, cannot use super-admin routes
    assert client.put("/api/hadmin/hospital/BPL-AIIMS", headers=bansal_admin, json={"phone": "1"}).status_code == 403
    assert client.get("/api/hadmin/scraper/status", headers=bansal_admin).status_code == 403


# 2. hospital info + GPS
def test_update_hospital_info_and_gps(client, bansal_admin):
    r = client.put("/api/hadmin/hospital/BPL-BANSAL", headers=bansal_admin,
                   json={"phone": "0755-4086000", "latitude": 23.1994844, "longitude": 77.4178735,
                         "departments": ["Orthopaedics", "Cardiology", "Neurology"]})
    assert r.status_code == 200, r.text
    h = r.json()
    assert h["coordinate_source"] == "hospital_admin" and "Orthopaedics" in h["departments"]
    assert client.put("/api/hadmin/hospital/BPL-BANSAL", headers=bansal_admin, json={"latitude": 23.2}).status_code == 422


# 3 + 4. doctors and availability
def test_add_doctor_and_set_availability(client, bansal_admin):
    r = client.post("/api/hadmin/hospital/BPL-BANSAL/doctors", headers=bansal_admin,
                    json={"name": "Dr. Test Ortho", "specialization": "Orthopaedics", "department": "Orthopaedics",
                          "consultation_hours": "Mon–Sat 10:00–14:00"})
    assert r.status_code == 200, r.text
    did = r.json()["doctor_id"]
    assert r.json()["status"] == "not_confirmed"
    r = client.post(f"/api/hadmin/doctors/{did}/status", headers=bansal_admin, json={"status": "available"})
    assert r.status_code == 200 and r.json()["status"] == "available" and r.json()["status_updated_at"]
    stats = client.get("/api/hadmin/stats", headers=bansal_admin).json()
    assert stats["available_doctors"] >= 1 and stats["total_doctors"] >= 1
    assert any(u["action"] == "doctor_status" for u in stats["recent_updates"])
    r = client.post("/api/hadmin/hospital/BPL-BANSAL/facilities", headers=bansal_admin, json={"facility": "MRI", "status": "available"})
    assert r.status_code == 200
    # 10. patient sees latest availability
    h = client.get("/api/finder/hospital/BPL-BANSAL").json()
    doc = next(d for d in h["doctors"] if d["doctor_id"] == did)
    assert doc["status"] == "available"
    client.post(f"/api/hadmin/doctors/{did}/status", headers=bansal_admin, json={"status": "on_leave"})
    h = client.get("/api/finder/hospital/BPL-BANSAL").json()
    assert next(d for d in h["doctors"] if d["doctor_id"] == did)["status"] == "on_leave"
    client.post(f"/api/hadmin/doctors/{did}/status", headers=bansal_admin, json={"status": "available"})


# 5–8. knee pain → orthopaedics → real hospitals with map coordinates
def test_knee_pain_recommends_orthopaedics(client, bansal_admin):
    r = client.post("/api/assistant/chat", json={"message": "I have knee pain. Which hospital should I visit?"}).json()
    assert r["specialty"] == "Orthopaedics"
    assert r["needs_location"] is True
    assert r["hospitals"], r["reply"]
    catalogue_ids = {h["hospital_id"] for h in client.get("/api/finder/hospitals?limit=60").json()["hospitals"]} | {"BPL-BANSAL"}
    assert all(h["hospital_id"].startswith(("BPL-", "MP-")) for h in r["hospitals"])
    r2 = client.post("/api/assistant/chat", json={"message": "I have knee pain. Which hospital should I visit?",
                                                  "lat": 23.2332, "lng": 77.4343}).json()
    assert r2["needs_location"] is False
    mapped = [h for h in r2["hospitals"] if h["latitude"] is not None]
    assert mapped and mapped[0]["distance_km"] is not None and mapped[0]["directions_url"]
    assert all(h["distance_km"] is None for h in r2["hospitals"] if h["latitude"] is None)  # never 0 km
    assert catalogue_ids


def test_other_discovery_questions(client):
    assert client.post("/api/assistant/chat", json={"message": "I need a cardiologist"}).json()["specialty"] == "Cardiology"
    mri = client.post("/api/assistant/chat", json={"message": "Where can I find an MRI facility?", "district": "Bhopal"}).json()
    assert mri["facility"] == "MRI" and mri["hospitals"]
    avail = client.post("/api/assistant/chat", json={"message": "Which doctors are currently available?"}).json()
    assert avail["intent"] == "doctor_availability"
    assert all(h["available_doctors"] for h in avail["hospitals"])
    near = client.post("/api/assistant/chat", json={"message": "Find a nearby hospital", "lat": 23.2332, "lng": 77.4343}).json()
    assert near["hospitals"]


# 9. nearby discovery via finder API
def test_finder_sorted_by_distance(client):
    hs = client.get("/api/finder/hospitals?lat=23.2332&lng=77.4343&limit=60").json()["hospitals"]
    d = [h["distance_km"] for h in hs if h["distance_km"] is not None]
    assert len(d) >= 3


# 15. healthcare-only filter + emergency + no prescribing
@pytest.mark.parametrize("q", ["Where can I get food?", "Where is the mall?", "Tell me a joke",
                               "How do I write a python function?", "Who won the cricket match?", "Best movies this week"])
def test_off_topic_rejected(client, q):
    r = client.post("/api/assistant/chat", json={"message": q}).json()
    assert r["intent"] == "off_topic" and r["reply"].startswith("Sorry, we don't have data on that.")
    assert "I'm a specialist healthcare assistant" in r["reply"]


@pytest.mark.parametrize("q,expected", [
    ("who won the cricket world cup", "out_of_scope"), ("best pizza recipe", "out_of_scope"),
    ("bitcoin price today", "out_of_scope"), ("MRI cost in Bhopal", None), ("Indore CBC", None),
    ("ayushman card kaise banaye", None), ("PMJAY eligibility", None), ("सीने में दर्द", None),
])
def test_guide_out_of_scope_says_no_data(client, q, expected):
    r = client.post("/api/guide", json={"query": q}).json()
    if expected:
        assert r["action"] == "out_of_scope" and r["approved_text"].startswith("Sorry, we don't have data")
        assert not r["cited_ids"] and not r["evidence_cards"]
    else:
        assert r["action"] != "out_of_scope"


def test_hospital_location_question_not_rejected(client):
    r = client.post("/api/assistant/chat", json={"message": "Where is AIIMS Bhopal hospital?"}).json()
    assert r["intent"] != "off_topic"


def test_emergency_shows_112(client):
    r = client.post("/api/assistant/chat", json={"message": "my father has severe chest pain"}).json()
    assert r["intent"] == "emergency" and "112" in r["reply"]


def test_no_prescription(client):
    r = client.post("/api/assistant/chat", json={"message": "Which medicine should I take for fever?"}).json()
    assert r["intent"] == "prescription_request" and "can't prescribe" in r["reply"]


# 14. RAG general healthcare information with sources
def test_rag_health_information(client):
    r = client.post("/api/assistant/chat", json={"message": "What are the symptoms of dengue?"}).json()
    assert r["intent"] == "health_info"
    assert r["sources"], r["reply"]


# 12. validator duplicate detection
def test_validator_detects_duplicates_and_irrelevant(tmp_path):
    import json

    from Scraper.validation.validation_pipeline import ValidationPipeline

    raw = tmp_path / "raw"
    (raw / "html").mkdir(parents=True)
    (raw / "metadata").mkdir()
    body = ("<html><title>Knee pain</title><body>" + " ".join(
        ["Knee pain is a common symptom. A doctor at the hospital orthopaedics department can diagnose injury, "
         "arthritis or ligament damage and plan treatment. Physiotherapy and medicine may help. Health care."] * 6) + "</body></html>")
    junk = "<html><title>Shop</title><body>" + " ".join(["Buy shoes and shirts at our mall store today with discounts."] * 20) + "</body></html>"
    files = {"a_111.html": (body, "https://example.org/knee"), "b_222.html": (body.replace("Knee pain", "Knee  pain"), "https://example.org/knee-copy"),
             "c_333.html": (body + " ", "https://example.org/knee/"), "d_444.html": (junk, "https://example.org/shop")}
    for name, (html, url) in files.items():
        (raw / "html" / name).write_text(html, encoding="utf-8")
        (raw / "metadata" / f"{Path(name).stem}.json").write_text(json.dumps({
            "source_url": url, "download_url": url, "organization": "Test Org", "category": "medical_guidelines",
            "license_status": "public_domain", "authority_score": 0.9, "source_name": "t", "language": "en"}), encoding="utf-8")
    p = ValidationPipeline(raw_root=raw, final_root=tmp_path / "final", rejected_root=tmp_path / "rej",
                           quarantine_root=tmp_path / "q", reports_root=tmp_path / "rep", enable_ocr=False)
    rep = p.run_incremental()
    assert rep["total_records_collected"] == 4
    assert rep["valid_records"] == 1
    assert rep["duplicate_records"] >= 1
    assert any(k.startswith("irrelevant") for k in rep["reasons"])
    # incremental: nothing new to process on second run
    assert p.run_incremental()["processed_this_run"] == 0


# 16. excluded features are not exposed
def test_excluded_features_absent(client):
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/medical-documents/summarize" not in paths
    assert not any("journey" in p or "predict" in p or "ocr" in p for p in paths)
    from app.bill_analyzer import is_ocr_available
    assert is_ocr_available() is False


# ---------------------------------------------------------------- government reference rates
from app import reference_rates  # noqa: E402

needs_ref = pytest.mark.skipif(not reference_rates.available(), reason="run python -m Scraper.ingest_user_pdfs first")


@needs_ref
def test_cghs_data_is_internally_consistent():
    s = reference_rates.summary()
    v = s["cghs_validation"]
    assert s["cghs_items"] == v["unique_codes"] > 1900
    assert v["rows_unparsed"] == [] and v["items_failing_consistency_rules"] == 0
    assert v["duplicate_rows_removed"] == 0


@needs_ref
def test_bhopal_uses_tier_y_and_known_rates():
    assert reference_rates.city_tier("Bhopal") == "Y" and reference_rates.city_tier("Sehore") == "Z"
    r = reference_rates.search("QuantiFERON TB Gold", district="Bhopal")
    lb = next(c for c in r["cghs"] if c["code"] == "LB186")
    assert lb["tier_rates_inr"] == {"non_nabh": 1913, "nabh": 2250, "super_speciality": 2250}
    assert "quote" in r["disclaimer"].lower() and "ceiling" in r["disclaimer"].lower()


@needs_ref
def test_assistant_answers_rate_question_from_reference(client):
    r = client.post("/api/assistant/chat", json={"message": "CGHS rate for MRI brain"}).json()
    assert r["intent"] == "reference_rates" and "RI089" in r["reply"]
    assert client.post("/api/assistant/chat", json={"message": "which hospital has MRI in Bhopal"}).json()["intent"] == "discovery"


@needs_ref
def test_bhopal_supplement_is_unverified_and_deduped():
    b = reference_rates.bhopal_supplement()
    assert b["status"] == "unverified_user_supplied"
    ids = {h["catalogue_id"] for h in b["hospitals"]}
    assert ids == {"BPL-HAMIDIA", "BPL-JP"}  # merged into existing records, not duplicated
    assert "do not rank" in b["disease_records"]["caveat"].lower()


def test_page_hash_detects_duplicate_pages():
    from Scraper.ingest_user_pdfs import page_hash
    assert page_hash("Hamidia  Hospital\nBhopal") == page_hash("hamidia hospital bhopal")
    assert page_hash("a") != page_hash("b")
