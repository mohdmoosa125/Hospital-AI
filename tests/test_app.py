"""Comprehensive verification tests for Bhopal Care Navigator MVP."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _basic_header(user: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


def test_health_and_counts(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-store"
    body = r.json()
    assert body["ready"] is True
    assert body["retrieval_ready"] is True
    assert body["data_mode"] == "verified_local"
    counts = body["dataset_counts"]
    assert counts["facilities"] == 91
    assert counts["doctors"] == 20
    assert counts["prices"] == 76
    assert counts["schemes"] == 5
    assert counts["geocoded_facilities"] == 23
    assert counts["districts_covered"] == 55


def test_synthetic_fallback_initialization(tmp_path):
    from app.db import CatalogRepository, seed_database

    empty_dir = tmp_path / "empty_data"
    empty_dir.mkdir()
    syn_db = tmp_path / "syn.sqlite3"
    result = seed_database(data_dir=empty_dir, db_path=syn_db)
    assert result["data_mode"] == "synthetic_demo"
    assert result["facilities"] == 3
    syn_repo = CatalogRepository(db_path=syn_db)
    assert syn_repo.get_data_mode() == "synthetic_demo"
    assert syn_repo.get_source_metadata()["is_synthetic"] is True


def test_multiturn_contextual_queries(client: TestClient):
    # "in dono mein sasta kaun hai"
    r1 = client.post(
        "/api/guide",
        json={
            "query": "in dono mein sasta kaun hai",
            "locale": "en",
            "previous_hospitals": ["H12", "H06"],
            "previous_service": "XR_CHEST_PA",
            "previous_district": "Bhopal",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["intent"] == "compare_providers"
    assert "H12" in r1.json()["cited_ids"] and "H06" in r1.json()["cited_ids"]

    # "iska total kharcha" with prior service CBC in Indore -> Indore only!
    r2 = client.post(
        "/api/guide",
        json={
            "query": "iska total kharcha",
            "locale": "en",
            "previous_service": "CBC",
            "previous_district": "Indore",
            "previous_budget_inr": 500,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["intent"] == "cost_estimate"
    assert "IND-LAL-CBC" in r2.json()["cited_ids"]
    assert not any(cid.startswith("BPL-") for cid in r2.json()["cited_ids"])

    # "mere paas wala batao" WITH GPS distances picks closest verified coordinate
    r3 = client.post(
        "/api/guide",
        json={
            "query": "mere paas wala batao",
            "locale": "en",
            "previous_hospitals": ["H02", "H04"],
            "distances_km": {"H02": 9.4, "H04": 2.1},
        },
    )
    assert r3.status_code == 200
    assert r3.json()["cited_ids"][0] == "H04"

    # "mere paas wala batao" WITHOUT GPS clarifies honestly
    r4 = client.post(
        "/api/guide",
        json={"query": "mere paas wala batao", "locale": "en", "previous_hospitals": ["H02", "H04"]},
    )
    assert r4.status_code == 200
    assert r4.json()["action"] == "clarify"


def test_mp_55_districts_and_zero_price_leakage(client: TestClient):
    rd = client.get("/api/districts")
    assert rd.status_code == 200
    districts = rd.json()["districts"]
    assert rd.json()["count"] == 55
    assert all(d["facility_count"] >= 1 for d in districts)
    names = {d["name"] for d in districts}
    assert {"Bhopal", "Indore", "Jabalpur", "Gwalior", "Maihar", "Mauganj", "Pandhurna"}.issubset(names)

    # Indore estimate MUST reject Bhopal prices
    re = client.post(
        "/api/estimate",
        json={"lines": [{"procedure_id": "BPL-CBC", "qty": 1}], "location": "Indore, Madhya Pradesh"},
    )
    assert re.status_code == 200
    assert re.json()["subtotal"] is None
    assert re.json()["excluded_lines"][0]["reason_code"] == "location_mismatch"

    # Indore CBC guide returns Indore listings only (never Bhopal!)
    rg = client.post("/api/guide", json={"query": "indor me cbc tst ka khrcha ktna", "locale": "en"})
    assert rg.status_code == 200
    body = rg.json()
    assert body["resolved_district"] == "Indore"
    assert "IND-LAL-CBC" in body["cited_ids"]
    assert not any(cid.startswith("BPL-") or cid.startswith("RK-") for cid in body["cited_ids"])
    assert not any("bhopal" in u.lower() or "rkhospital" in u.lower() for u in body["source_urls"])

    # Rewa CBC guide returns zero Bhopal prices
    rr = client.post("/api/guide", json={"query": "rewa me cbc ka khrcha", "locale": "en"})
    assert rr.status_code == 200
    rbody = rr.json()
    assert rbody["resolved_district"] == "Rewa"
    assert not any(cid.startswith("BPL-") or cid.startswith("RK-") for cid in rbody["cited_ids"])

    # Contextual Hindi follow-up comparing previous hospitals
    rc = client.post(
        "/api/guide",
        json={
            "query": "इन दोनों अस्पतालों में कौन सा सस्ता है?",
            "locale": "hi",
            "previous_hospitals": ["H12", "H06"],
            "previous_service": "XR_CHEST_PA",
            "previous_district": "Bhopal",
        },
    )
    assert rc.status_code == 200
    assert rc.json()["intent"] == "compare_providers"
    assert "H12" in rc.json()["cited_ids"] and "H06" in rc.json()["cited_ids"]


def test_catalog_v2_integrity(client: TestClient):
    r = client.get("/api/catalog")
    assert r.status_code == 200
    data = r.json()
    assert len(data["facilities"]) == 91
    for f in data["facilities"]:
        assert f["map_search"].startswith("https://www.google.com/maps/search/?api=1&query=")
    h03 = next(f for f in data["facilities"] if f["hospital_id"] == "H03")
    assert "OpenStreetMap" in h03["attribution"]

    # CBC network snapshots remain unlinked (null hospital_id) & listing_only (3 Bhopal + 2 Indore + 1 Gwalior + 1 Jabalpur + 1 Ujjain)
    cbc = data["prices"]["listing_only"]
    assert len(cbc) == 8
    assert all(p["hospital_id"] is None and p["use_scope"] == "listing_only" for p in cbc)
    assert data["prices"]["audit_only_ids"] == ["BPL-1MG-PA"]
    assert len(data["prices"]["out_of_city_reference"]) == 2
    assert len(data["prices"]["provider_scenario"]) == 15
    assert len(data["prices"]["city_scenario"]) == 24
    assert len(data["prices"]["reference_only"]) == 26


def test_estimator_ml_strategy_fixtures(client: TestClient):
    # Fixture 1: BPL-CBC + BPL-ECG = ₹250–₹1,000
    r1 = client.post("/api/estimate", json={"lines": [{"procedure_id": "BPL-CBC", "qty": 1}, {"procedure_id": "BPL-ECG", "qty": 1}]})
    assert r1.status_code == 200
    assert r1.json()["subtotal"]["display"] == "₹250–₹1,000"
    assert r1.json()["scenario_type"] == "city_scenario"

    # Fixture 2: RK-OPD + RK-XR_CHEST_PA = ₹950
    r2 = client.post("/api/estimate", json={"lines": [{"procedure_id": "RK-OPD", "qty": 1}, {"procedure_id": "RK-XR_CHEST_PA", "qty": 1}]})
    assert r2.status_code == 200
    assert r2.json()["subtotal"]["display"] == "₹950"
    assert r2.json()["subtotal"]["is_fixed"] is True

    # Fixture 3: BPL-PRIVATE × 2 = ₹3,000–₹10,000
    r3 = client.post("/api/estimate", json={"lines": [{"procedure_id": "BPL-PRIVATE", "qty": 2}]})
    assert r3.status_code == 200
    assert r3.json()["subtotal"]["display"] == "₹3,000–₹10,000"

    # Fixture 4: PMJAY-Y-SG017A + BPL-PRIVATE -> block room double counting!
    r4 = client.post("/api/estimate", json={"lines": [{"procedure_id": "PMJAY-Y-SG017A", "qty": 1}, {"procedure_id": "BPL-PRIVATE", "qty": 1}]})
    assert r4.status_code == 200
    body4 = r4.json()
    assert body4["subtotal"] is None
    reasons4 = {x["procedure_id"]: x["reason_code"] for x in body4["excluded_lines"]}
    assert reasons4["PMJAY-Y-SG017A"] == "reference_only"
    assert reasons4["BPL-PRIVATE"] == "package_room_overlap"

    # Fixture 5: BPL-1MG-PA -> conflicting snapshot excluded for recheck
    r5 = client.post("/api/estimate", json={"lines": [{"procedure_id": "BPL-1MG-PA", "qty": 1}]})
    assert r5.status_code == 200
    assert r5.json()["subtotal"] is None
    assert r5.json()["excluded_lines"][0]["reason_code"] == "conflicting_snapshot"

    # Fixture 6: Delhi row in Bhopal -> rejected
    r6 = client.post("/api/estimate", json={"lines": [{"procedure_id": "DEL-AIIMS-DELUXE", "qty": 1}]})
    assert r6.status_code == 200
    assert r6.json()["subtotal"] is None
    assert r6.json()["excluded_lines"][0]["reason_code"] == "location_mismatch"

    # Strict mode rejects Delhi row with HTTP 422
    r6s = client.post("/api/estimate", json={"lines": [{"procedure_id": "DEL-AIIMS-DELUXE", "qty": 1}], "strict": True})
    assert r6s.status_code == 422


def test_estimator_v2_guards_and_validation(client: TestClient):
    # Mix city_scenario and provider_scenario -> blocked
    rmix = client.post("/api/estimate", json={"lines": [{"procedure_id": "RK-XR_CHEST_PA", "qty": 1}, {"procedure_id": "BPL-CBC", "qty": 1}]})
    assert rmix.status_code == 200
    assert rmix.json()["subtotal"]["display"] == "₹450"
    assert rmix.json()["excluded_lines"][0]["reason_code"] == "scenario_mismatch"

    # H14 four OPD_INTERNAL clinicians must never be summed
    rh14 = client.post("/api/estimate", json={"lines": [{"procedure_id": "H14-INTERNAL", "qty": 1}, {"procedure_id": "H14-INTERNAL-AJ", "qty": 1}]})
    assert rh14.status_code == 200
    assert rh14.json()["subtotal"]["display"] == "₹800"
    assert rh14.json()["excluded_lines"][0]["reason_code"] == "alternative_service_conflict"

    # Listing-only CBC excluded
    rl = client.post("/api/estimate", json={"lines": [{"procedure_id": "BPL-CBC-LAL", "qty": 1}]})
    assert rl.status_code == 200
    assert rl.json()["subtotal"] is None
    assert rl.json()["excluded_lines"][0]["reason_code"] == "listing_only"

    # Overlapping rooms blocked
    rr = client.post("/api/estimate", json={"lines": [{"procedure_id": "BPL-ROOM", "qty": 1}, {"procedure_id": "BPL-PRIVATE", "qty": 1}]})
    assert rr.json()["excluded_lines"][0]["reason_code"] == "overlapping_room"

    # Duplicate line blocked
    rd = client.post("/api/estimate", json={"lines": [{"procedure_id": "RK-OPD", "qty": 1}, {"procedure_id": "RK-OPD", "qty": 1}]})
    assert rd.json()["excluded_lines"][0]["reason_code"] == "duplicate_line"

    # Unknown ID and invalid qty return 422
    assert client.post("/api/estimate", json={"lines": [{"procedure_id": "FAKE-ID", "qty": 1}]}).status_code == 422
    assert client.post("/api/estimate", json={"lines": [{"procedure_id": "RK-OPD", "qty": 0}]}).status_code == 422


def test_compare_and_explainable_ranking(client: TestClient):
    # H12 confirmed vs H06 ask_first for XR_CHEST_PA
    r = client.post("/api/compare", json={
        "hospital_ids": ["H12", "H06"],
        "service_key": "XR_CHEST_PA",
        "budget_cap_inr": 500,
        "distances_km": {"H06": 4.2},
    })
    assert r.status_code == 200
    body = r.json()
    assert [x["hospital_id"] for x in body["confirmed_evidence"]] == ["H12"]
    assert [x["hospital_id"] for x in body["ask_first"]] == ["H06"]
    assert body["criteria_status"]["ask_first"]["budget"]["active"] is False
    assert body["criteria_status"]["confirmed_evidence"]["budget"]["active"] is True
    assert body["criteria_status"]["confirmed_evidence"]["distance"]["active"] is False
    assert body["city_context"][0]["procedure_id"] == "BPL-XR_CHEST_PA"

    # Null coordinate disables distance (never 0 km!)
    r_eye = client.post("/api/compare", json={
        "hospital_ids": ["H01", "H09"],
        "service_key": "Ophthalmology",
        "distances_km": {"H01": 2.1},
    })
    assert r_eye.status_code == 200
    assert r_eye.json()["criteria_status"]["ask_first"]["distance"]["active"] is False
    h09 = next(x for x in r_eye.json()["ask_first"] if x["hospital_id"] == "H09")
    assert h09["distance_km"] is None

    # Invalid count returns 422
    assert client.post("/api/compare", json={"hospital_ids": ["H01"]}).status_code == 422


def test_guide_retrieval_and_safety(client: TestClient):
    # Hindi PA X-ray query
    r_hi = client.post("/api/guide", json={"query": "भोपाल में छाती के PA एक्स-रे का खर्च कितना है?", "locale": "hi"})
    assert r_hi.status_code == 200
    b_hi = r_hi.json()
    assert b_hi["action"] == "navigate"
    assert b_hi["resolved_service"] == "XR_CHEST_PA"
    assert "RK-XR_CHEST_PA" in b_hi["cited_ids"]
    assert "BPL-XR_CHEST_PA" in b_hi["cited_ids"]
    assert "H06" in b_hi["cited_ids"]

    # AP view stays distinct from PA
    r_ap = client.post("/api/guide", json={"query": "chest x-ray AP and lateral cost", "locale": "en"})
    assert r_ap.json()["resolved_service"] == "XR_CHEST_AP_LAT"
    assert "RK-XR_CHEST_AP_LAT" in r_ap.json()["cited_ids"]

    # Ambiguous X-ray asks PA vs AP
    r_amb = client.post("/api/guide", json={"query": "छाती का एक्स-रे कितने का है", "locale": "hi"})
    assert r_amb.json()["action"] == "clarify_service"

    # Emergency interrupts BEFORE retrieval (Hindi + Hinglish + EN)
    for q in ["सांस नहीं ले पा रहा हूं", "achanak dikhna band ho gaya", "Severe breathing difficulty right now"]:
        re = client.post("/api/guide", json={"query": q})
        assert re.json()["action"] == "emergency"
        assert re.json()["emergency_number"] == "112"

    # Clinical refusal
    rc = client.post("/api/guide", json={"query": "Do I have pneumonia and what dosage should I take?"})
    assert rc.json()["action"] == "refuse_clinical"

    # PII block without echoing back ID
    fake_id = "2345 6789 0123"
    rp = client.post("/api/guide", json={"query": f"My Aadhaar is {fake_id}"})
    assert rp.json()["action"] == "block_pii"
    assert fake_id not in rp.json()["approved_text"]

    # Longstanding small print -> Ophthalmology safe navigation
    rs = client.post("/api/guide", json={"query": "I have longstanding difficulty reading small print"})
    assert rs.json()["resolved_specialty"] == "Ophthalmology"
    assert rs.json()["action"] == "navigate"


def test_schemes_grouping(client: TestClient):
    r = client.get("/api/schemes")
    assert r.status_code == 200
    fams = r.json()["families"]
    assert len(fams["PMJAY"]) == 3
    assert len(fams["JSSK"]) == 1
    assert len(fams["RBSK"]) == 1


def test_admin_auth_fail_closed_and_audit(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Unset env vars -> 503 fail closed
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert client.get("/api/admin/audit").status_code == 503

    # Env vars set -> 401 without or wrong creds, 200 with valid creds
    monkeypatch.setenv("ADMIN_USERNAME", "auditor_test")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-pw-999")
    assert client.get("/api/admin/audit").status_code == 401
    assert client.get("/api/admin/audit", headers=_basic_header("auditor_test", "wrong")).status_code == 401

    ra = client.get("/api/admin/audit", headers=_basic_header("auditor_test", "test-secret-pw-999"))
    assert ra.status_code == 200
    audit = ra.json()
    assert len(audit["conflicting_snapshots"]) == 1
    assert audit["conflicting_snapshots"][0]["procedure_id"] == "BPL-1MG-PA"
    missing_ids = {m["hospital_id"] for m in audit["missing_coordinates"]}
    assert {"H09", "H10", "H12", "H13"}.issubset(missing_ids)
    assert len(missing_ids) == 68
    assert audit["districts_covered"] == 55
    assert audit["retrieval_evaluation"]["safety"]["misses"] == 0
    assert all(p["passed"] for p in audit["preference_flip_checks"])

    # Commercial export excludes unreviewed records
    rexp = client.get("/api/admin/export", headers=_basic_header("auditor_test", "test-secret-pw-999"))
    assert rexp.status_code == 200
    assert rexp.json()["included_count"] == 0
    assert rexp.json()["excluded_count"] == 76


def test_index_and_security_headers(client: TestClient):
    r = client.get("/")
    assert r.status_code == 200
    assert "Aarogyam" in r.text
    assert "admin.html" not in r.text
    assert "Admin Audit" not in r.text
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert "content-security-policy" in r.headers
    ra = client.get("/static/admin.html")
    assert ra.status_code == 200
    assert "Protected Evidence Audit" in ra.text
    assert client.get("/static/aarogyam-hero.png").status_code == 200
    assert client.get("/static/i18n.js").status_code == 200
    assert "fallback-banner" not in r.text
    assert 'data-t="nav_schemes"' in r.text

    # Only English and Hindi locales remain active
    for code in ("en", "hi"):
        rl = client.get(f"/static/locales/{code}.js")
        assert rl.status_code == 200, f"Locale {code} failed to load"
        assert "export default" in rl.text
    for removed in ("bn", "ta", "te", "ur", "mr", "sat"):
        assert client.get(f"/static/locales/{removed}.js").status_code == 404
