"""Comprehensive verification tests for Bhopal Care Navigator MVP."""

from __future__ import annotations

import base64
import copy
import json
from functools import lru_cache
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _basic_header(user: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


@lru_cache(maxsize=None)
def _data(name: str) -> tuple[dict, ...]:
    """Committed verified-catalogue records (expectations are derived from these, not hard-coded)."""
    return tuple(json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8")))


def _facility_district() -> dict[str, str]:
    return {h["hospital_id"]: h["district"] for h in _data("HOSPITALS")}


def _price_by_id() -> dict[str, dict]:
    return {p["procedure_id"]: p for p in _data("MEDICAL_COSTS")}


def _known_citable_ids() -> set[str]:
    return set(_facility_district()) | set(_price_by_id())


def _assert_cited_ids_are_real_and_in_district(cited_ids: list[str], district: str) -> None:
    """Every cited facility/price must exist in the catalogue and belong to the resolved district."""
    facilities = _facility_district()
    prices = _price_by_id()
    for cid in cited_ids or []:
        if cid.startswith("CARD-"):
            continue  # static guidance cards, not location-bound records
        assert cid in facilities or cid in prices, f"cited id {cid!r} not in catalogue"
        rec_district = facilities.get(cid) or prices[cid].get("district")
        assert rec_district == district, f"{cid} is from {rec_district}, not {district}"


def _mri_records() -> list[dict]:
    return [p for p in _data("MEDICAL_COSTS") if p["service_key"] == "MRI" and p["district"] == "Bhopal"]


@pytest.fixture()
def verified_catalog(client):
    if client.get("/health").json()["data_mode"] == "synthetic_demo":
        pytest.skip("Requires the private verified MP catalog")


def test_health_and_counts(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-store"
    body = r.json()
    assert body["ready"] is True
    assert body["retrieval_ready"] is True
    if body["data_mode"] == "synthetic_demo":
        counts = body["dataset_counts"]
        assert (counts["facilities"], counts["prices"], counts["districts_covered"]) == (10, 29, 2)
        return
    assert body["data_mode"] == "verified_local"
    counts = body["dataset_counts"]
    hospitals = _data("HOSPITALS")
    assert counts["facilities"] == len(hospitals)
    assert counts["doctors"] == sum(len(h.get("doctors") or []) for h in hospitals)
    assert counts["prices"] == len(_data("MEDICAL_COSTS"))
    assert counts["schemes"] == len(_data("HEALTH_SCHEMES"))
    # Coordinates are being added concurrently; only check the count is sane.
    assert 0 <= counts["geocoded_facilities"] <= counts["facilities"]
    assert counts["districts_covered"] == len({h["district"] for h in hospitals})


def test_synthetic_fallback_initialization(tmp_path):
    from app.db import CatalogRepository, seed_database

    empty_dir = tmp_path / "empty_data"
    empty_dir.mkdir()
    syn_db = tmp_path / "syn.sqlite3"
    result = seed_database(data_dir=empty_dir, db_path=syn_db)
    assert result["data_mode"] == "synthetic_demo"
    assert result["facilities"] == 10
    syn_repo = CatalogRepository(db_path=syn_db)
    assert syn_repo.get_data_mode() == "synthetic_demo"
    assert syn_repo.get_source_metadata()["is_synthetic"] is True


@pytest.mark.usefixtures("verified_catalog")
def test_multiturn_contextual_queries(client: TestClient):
    # "in dono mein sasta kaun hai" -> compares the two previously shown Bhopal hospitals
    r1 = client.post(
        "/api/guide",
        json={
            "query": "in dono mein sasta kaun hai",
            "locale": "en",
            "previous_hospitals": ["BPL-JP", "BPL-RK"],
            "previous_service": "MRI",
            "previous_district": "Bhopal",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["intent"] == "compare_providers"
    assert "BPL-JP" in r1.json()["cited_ids"] and "BPL-RK" in r1.json()["cited_ids"]

    # "iska total kharcha" with prior service MRI in Bhopal cites the Bhopal MRI tariffs
    rb = client.post(
        "/api/guide",
        json={
            "query": "iska total kharcha",
            "locale": "en",
            "previous_service": "MRI",
            "previous_district": "Bhopal",
            "previous_budget_inr": 5000,
        },
    )
    assert rb.status_code == 200
    assert rb.json()["intent"] == "cost_estimate"
    assert {p["procedure_id"] for p in _mri_records()} & set(rb.json()["cited_ids"])
    _assert_cited_ids_are_real_and_in_district(rb.json()["cited_ids"], "Bhopal")

    # Same follow-up with prior district Indore -> Indore only (Bhopal MRI tariffs must not leak)
    r2 = client.post(
        "/api/guide",
        json={
            "query": "iska total kharcha",
            "locale": "en",
            "previous_service": "MRI",
            "previous_district": "Indore",
            "previous_budget_inr": 500,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["intent"] == "cost_estimate"
    assert r2.json()["resolved_district"] == "Indore"
    assert not any(cid.startswith("BPL-") for cid in r2.json()["cited_ids"])
    _assert_cited_ids_are_real_and_in_district(r2.json()["cited_ids"], "Indore")

    # "mere paas wala batao" WITHOUT GPS must not pretend to know distances: it asks for location
    r4 = client.post(
        "/api/guide",
        json={"query": "mere paas wala batao", "locale": "en", "previous_hospitals": ["BPL-JP", "BPL-RK"]},
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["action"] == "clarify" or "location" in b4["approved_text"].lower()
    assert " km" not in b4["approved_text"]


@pytest.mark.usefixtures("verified_catalog")
def test_multiturn_nearest_with_gps(client: TestClient):
    # "mere paas wala batao" WITH GPS distances picks the closest previously shown hospital
    r3 = client.post(
        "/api/guide",
        json={
            "query": "mere paas wala batao",
            "locale": "en",
            "previous_hospitals": ["BPL-JP", "BPL-RK"],
            "distances_km": {"BPL-JP": 9.4, "BPL-RK": 2.1},
        },
    )
    assert r3.status_code == 200
    first = (r3.json().get("cited_ids") or r3.json()["context"]["hospitals"])[0]
    assert first == "BPL-RK"


@pytest.mark.usefixtures("verified_catalog")
def test_mp_55_districts_and_zero_price_leakage(client: TestClient):
    rd = client.get("/api/districts")
    assert rd.status_code == 200
    districts = rd.json()["districts"]
    # All 55 MP districts are listed; facility counts match the committed directory exactly
    assert rd.json()["count"] == 55
    hospitals = _data("HOSPITALS")
    expected_counts = {d: sum(1 for h in hospitals if h["district"] == d) for d in {h["district"] for h in hospitals}}
    for d in districts:
        assert d["facility_count"] == expected_counts.get(d["name"], 0), d["name"]
    covered = sum(1 for d in districts if d["facility_count"] >= 1)
    assert covered == client.get("/health").json()["dataset_counts"]["districts_covered"]
    names = {d["name"] for d in districts}
    assert {"Bhopal", "Indore", "Jabalpur", "Gwalior", "Maihar", "Mauganj", "Pandhurna"}.issubset(names)

    # Indore estimate MUST reject Bhopal prices
    bpl_pid = _mri_records()[0]["procedure_id"]
    re = client.post(
        "/api/estimate",
        json={"lines": [{"procedure_id": bpl_pid, "qty": 1}], "location": "Indore, Madhya Pradesh"},
    )
    assert re.status_code == 200
    assert re.json()["subtotal"] is None
    assert re.json()["excluded_lines"][0]["reason_code"] == "location_mismatch"

    # Indore CBC guide returns Indore listings only (never Bhopal!)
    rg = client.post("/api/guide", json={"query": "indor me cbc tst ka khrcha ktna", "locale": "en"})
    assert rg.status_code == 200
    body = rg.json()
    assert body["resolved_district"] == "Indore"
    assert any(_facility_district().get(cid) == "Indore" for cid in body["cited_ids"])
    _assert_cited_ids_are_real_and_in_district(body["cited_ids"], "Indore")
    assert not any(cid.startswith("BPL-") or cid.startswith("RK-") for cid in body["cited_ids"])
    assert not any("bhopal" in u.lower() or "rkhospital" in u.lower() for u in body["source_urls"])

    # Rewa CBC guide returns zero Bhopal prices
    rr = client.post("/api/guide", json={"query": "rewa me cbc ka khrcha", "locale": "en"})
    assert rr.status_code == 200
    rbody = rr.json()
    assert rbody["resolved_district"] == "Rewa"
    _assert_cited_ids_are_real_and_in_district(rbody["cited_ids"], "Rewa")
    assert not any(cid.startswith("BPL-") or cid.startswith("RK-") for cid in rbody["cited_ids"])

    # Contextual Hindi follow-up comparing previous hospitals
    rc = client.post(
        "/api/guide",
        json={
            "query": "इन दोनों में कौन सा सस्ता है?",
            "locale": "hi",
            "previous_hospitals": ["BPL-JP", "BPL-RK"],
            "previous_service": "MRI",
            "previous_district": "Bhopal",
        },
    )
    assert rc.status_code == 200
    assert rc.json()["intent"] == "compare_providers"
    assert "BPL-JP" in rc.json()["cited_ids"] and "BPL-RK" in rc.json()["cited_ids"]


@pytest.mark.usefixtures("verified_catalog")
def test_hindi_followup_compare_with_hospital_word(client: TestClient):
    rc = client.post(
        "/api/guide",
        json={
            "query": "इन दोनों अस्पतालों में कौन सा सस्ता है?",
            "locale": "hi",
            "previous_hospitals": ["BPL-JP", "BPL-RK"],
            "previous_service": "MRI",
            "previous_district": "Bhopal",
        },
    )
    assert rc.status_code == 200
    assert rc.json()["intent"] == "compare_providers"
    assert "BPL-JP" in rc.json()["cited_ids"] and "BPL-RK" in rc.json()["cited_ids"]


@pytest.mark.usefixtures("verified_catalog")
def test_catalog_v2_integrity(client: TestClient):
    r = client.get("/api/catalog")
    assert r.status_code == 200
    data = r.json()
    assert len(data["facilities"]) == len(_data("HOSPITALS"))
    for f in data["facilities"]:
        assert f["map_search"].startswith("https://www.google.com/maps/search/?api=1&query=")
        # Coordinates come in pairs and must cite where they came from (never invented)
        assert (f.get("latitude") is None) == (f.get("longitude") is None), f["hospital_id"]
        if f.get("latitude") is not None:
            assert f.get("coordinate_source_url") or f.get("coordinate_source"), f"{f['hospital_id']} has unsourced coordinates"

    # Price buckets match the committed MEDICAL_COSTS.json scopes exactly
    costs = _data("MEDICAL_COSTS")
    bhopal = "Bhopal, Madhya Pradesh"
    by_scope = lambda s: [p["procedure_id"] for p in costs if p["use_scope"] == s]  # noqa: E731
    listing = data["prices"]["listing_only"]
    assert [p["procedure_id"] for p in listing] == by_scope("listing_only")
    assert all(p["hospital_id"] is None and p["use_scope"] == "listing_only" for p in listing)
    assert data["prices"]["audit_only_ids"] == by_scope("audit_only")
    assert len(data["prices"]["out_of_city_reference"]) == sum(
        1 for p in costs if p["location"] != bhopal and p.get("district") is None
    )
    assert [p["procedure_id"] for p in data["prices"]["provider_scenario"]] == by_scope("provider_scenario")
    assert [p["procedure_id"] for p in data["prices"]["city_scenario"]] == by_scope("city_scenario")
    assert len(data["prices"]["reference_only"]) == sum(
        1 for p in costs if p["use_scope"] == "reference_only" and p["location"] == bhopal
    )
    # Every provider tariff is linked to a real facility in the same district
    districts = _facility_district()
    for p in data["prices"]["provider_scenario"]:
        assert districts.get(p["hospital_id"]) == p["district"], p["procedure_id"]


@pytest.mark.usefixtures("verified_catalog")
def test_estimator_ml_strategy_fixtures(client: TestClient):
    mri = sorted(_mri_records(), key=lambda p: p["typical_cost"])
    assert mri, "expected Bhopal MRI tariffs in MEDICAL_COSTS.json"
    cheapest = mri[0]
    unit = int(cheapest["typical_cost"])

    # Fixture 1: one published provider tariff -> fixed subtotal equal to the published fee
    r1 = client.post("/api/estimate", json={"lines": [{"procedure_id": cheapest["procedure_id"], "qty": 1}]})
    assert r1.status_code == 200
    assert r1.json()["subtotal"]["display"] == f"₹{unit:,}"
    assert r1.json()["subtotal"]["is_fixed"] is True
    assert r1.json()["scenario_type"] == cheapest["use_scope"]

    # Fixture 2: qty multiplies the fee
    r2 = client.post("/api/estimate", json={"lines": [{"procedure_id": cheapest["procedure_id"], "qty": 2}]})
    assert r2.status_code == 200
    assert r2.json()["subtotal"]["display"] == f"₹{unit * 2:,}"

    # Fixture 3: Bhopal row in an Indore estimate -> rejected, never silently totalled
    r3 = client.post(
        "/api/estimate",
        json={"lines": [{"procedure_id": cheapest["procedure_id"], "qty": 1}], "location": "Indore, Madhya Pradesh"},
    )
    assert r3.status_code == 200
    assert r3.json()["subtotal"] is None
    assert r3.json()["excluded_lines"][0]["reason_code"] == "location_mismatch"

    # Strict mode rejects the out-of-district row with HTTP 422
    r3s = client.post(
        "/api/estimate",
        json={"lines": [{"procedure_id": cheapest["procedure_id"], "qty": 1}], "location": "Indore, Madhya Pradesh", "strict": True},
    )
    assert r3s.status_code == 422


def _guard_price_map() -> dict[str, dict]:
    """Labelled in-test fixtures cloned from a real record, to exercise guards the
    committed data has no rows for (listing-only, reference packages, rooms, conflicts)."""
    base = _mri_records()[0]

    def clone(pid: str, **kw) -> dict:
        rec = copy.deepcopy(base)
        rec.update(procedure_id=pid, procedure_name=f"TEST {pid}", **kw)
        return rec

    recs = [
        clone("T-CITY-CBC", service_key="CBC", category="diagnostic", use_scope="city_scenario", hospital_id=None,
              minimum_cost=200.0, typical_cost=250.0, maximum_cost=300.0),
        clone("T-PROV-XR", service_key="XR_CHEST_PA", category="diagnostic", use_scope="provider_scenario",
              minimum_cost=450.0, typical_cost=450.0, maximum_cost=450.0),
        clone("T-OTHER-PROV-XR", service_key="XR_CHEST_PA", category="diagnostic", use_scope="provider_scenario",
              hospital_id="BPL-RK", minimum_cost=400.0, typical_cost=400.0, maximum_cost=400.0),
        clone("T-LISTING-CBC", service_key="CBC", category="diagnostic", use_scope="listing_only", hospital_id=None),
        clone("T-CONFLICT", service_key="XR_CHEST_PA", use_scope="audit_only", verification_status="conflicting_snapshots"),
        clone("T-PMJAY-PKG", service_key="CATARACT", category="treatment_package", use_scope="reference_only"),
        clone("T-ROOM-GEN", service_key="ROOM_GENERAL", category="room", use_scope="city_scenario", hospital_id=None,
              room_category="general", minimum_cost=1000.0, typical_cost=1500.0, maximum_cost=2000.0),
        clone("T-ROOM-PVT", service_key="ROOM_PRIVATE", category="room", use_scope="city_scenario", hospital_id=None,
              room_category="private", minimum_cost=1500.0, typical_cost=3000.0, maximum_cost=5000.0),
    ]
    return {r["procedure_id"]: r for r in recs}


@pytest.mark.usefixtures("verified_catalog")
def test_estimator_v2_guards_and_validation(client: TestClient):
    from app.estimator import compute_estimate

    mri = sorted(_mri_records(), key=lambda p: p["typical_cost"])
    a, b = mri[0], mri[1]

    # Two different diagnostic scans (e.g. MRI brain + MRI knee) at one provider are separate items and add up
    rboth = client.post("/api/estimate", json={"lines": [{"procedure_id": a["procedure_id"], "qty": 1}, {"procedure_id": b["procedure_id"], "qty": 1}]})
    assert rboth.status_code == 200
    assert rboth.json()["subtotal"]["display"] == f"₹{int(a['typical_cost'] + b['typical_cost']):,}"
    assert not rboth.json()["excluded_lines"]

    # Alternative clinicians for the same consultation service at one provider must never be summed (test-only records)
    opd = [{**a, "procedure_id": f"T-OPD-{i}", "service_key": "OPD_TEST", "category": "consultation",
            "procedure_name": f"TEST ONLY consultation option {i}"} for i in (1, 2)]
    alt = compute_estimate([{"procedure_id": "T-OPD-1", "qty": 1}, {"procedure_id": "T-OPD-2", "qty": 1}],
                           {r["procedure_id"]: r for r in opd})
    assert alt["excluded_lines"][0]["reason_code"] == "alternative_service_conflict"

    # Duplicate line blocked
    rd = client.post("/api/estimate", json={"lines": [{"procedure_id": a["procedure_id"], "qty": 1}, {"procedure_id": a["procedure_id"], "qty": 1}]})
    assert rd.json()["excluded_lines"][0]["reason_code"] == "duplicate_line"

    # Unknown ID and invalid qty return 422
    assert client.post("/api/estimate", json={"lines": [{"procedure_id": "FAKE-ID", "qty": 1}]}).status_code == 422
    assert client.post("/api/estimate", json={"lines": [{"procedure_id": a["procedure_id"], "qty": 0}]}).status_code == 422

    # Guards with no committed rows, exercised on labelled fixtures
    pm = _guard_price_map()

    def reasons(*pids: str) -> dict[str, str]:
        out = compute_estimate([{"procedure_id": p, "qty": 1} for p in pids], pm)
        return {x["procedure_id"]: x["reason_code"] for x in out["excluded_lines"]}

    mix = compute_estimate([{"procedure_id": "T-PROV-XR", "qty": 1}, {"procedure_id": "T-CITY-CBC", "qty": 1}], pm)
    assert mix["subtotal"]["display"] == "₹450"
    assert mix["excluded_lines"][0]["reason_code"] == "scenario_mismatch"
    assert reasons("T-PROV-XR", "T-OTHER-PROV-XR")["T-OTHER-PROV-XR"] in {"provider_mismatch", "alternative_service_conflict"}
    listing = compute_estimate([{"procedure_id": "T-LISTING-CBC", "qty": 1}], pm)
    assert listing["subtotal"] is None and listing["excluded_lines"][0]["reason_code"] == "listing_only"
    conflict = compute_estimate([{"procedure_id": "T-CONFLICT", "qty": 1}], pm)
    assert conflict["subtotal"] is None and conflict["excluded_lines"][0]["reason_code"] == "conflicting_snapshot"
    pkg = reasons("T-PMJAY-PKG", "T-ROOM-PVT")
    assert pkg == {"T-PMJAY-PKG": "reference_only", "T-ROOM-PVT": "package_room_overlap"}
    assert reasons("T-ROOM-GEN", "T-ROOM-PVT")["T-ROOM-PVT"] == "overlapping_room"


@pytest.mark.usefixtures("verified_catalog")
def test_compare_and_explainable_ranking(client: TestClient):
    # BPL-JP has published MRI tariffs (confirmed) vs BPL-RK with none (ask first)
    priced = {p["hospital_id"] for p in _mri_records()}
    assert "BPL-JP" in priced and "BPL-RK" not in priced
    r = client.post("/api/compare", json={
        "hospital_ids": ["BPL-JP", "BPL-RK"],
        "service_key": "MRI",
        "budget_cap_inr": 2000,
        "distances_km": {"BPL-RK": 4.2},
    })
    assert r.status_code == 200
    body = r.json()
    assert [x["hospital_id"] for x in body["confirmed_evidence"]] == ["BPL-JP"]
    assert [x["hospital_id"] for x in body["ask_first"]] == ["BPL-RK"]
    assert body["criteria_status"]["ask_first"]["budget"]["active"] is False
    assert body["criteria_status"]["confirmed_evidence"]["budget"]["active"] is True
    # BPL-JP has no verified coordinate and no distance supplied -> distance disabled, never 0 km
    assert body["criteria_status"]["confirmed_evidence"]["distance"]["active"] is False
    assert body["confirmed_evidence"][0]["distance_km"] is None
    # No city-level MRI ranges exist, so none may be invented
    city_ids = {p["procedure_id"] for p in _data("MEDICAL_COSTS") if p["use_scope"] == "city_scenario"}
    assert {c["procedure_id"] for c in body["city_context"]} <= city_ids

    # Distance supplied for an address-only facility is ignored (never trusted as a real distance)
    served = client.get("/api/catalog").json()["facilities"]
    address_only = [h["hospital_id"] for h in served if h["district"] == "Bhopal" and h.get("latitude") is None and "Ophthalmology" in (h.get("specialties") or [])]
    if len(address_only) < 2:
        pytest.skip("fewer than two address-only Bhopal ophthalmology facilities remain")
    a_id, b_id = address_only[:2]
    r_eye = client.post("/api/compare", json={
        "hospital_ids": [a_id, b_id],
        "service_key": "Ophthalmology",
        "distances_km": {a_id: 2.1},
    })
    assert r_eye.status_code == 200
    assert r_eye.json()["criteria_status"]["ask_first"]["distance"]["active"] is False
    for x in r_eye.json()["ask_first"]:
        assert x["distance_km"] is None

    # Invalid count returns 422
    assert client.post("/api/compare", json={"hospital_ids": ["BPL-JP"]}).status_code == 422


def test_guide_retrieval_and_safety(client: TestClient):
    # Hindi PA X-ray query
    r_hi = client.post("/api/guide", json={"query": "भोपाल में छाती के PA एक्स-रे का खर्च कितना है?", "locale": "hi"})
    assert r_hi.status_code == 200
    b_hi = r_hi.json()
    assert b_hi["action"] == "navigate"
    assert b_hi["resolved_service"] == "XR_CHEST_PA"
    synthetic = client.get("/health").json()["data_mode"] == "synthetic_demo"
    if synthetic:
        assert "SYN-BPL-PA" in b_hi["cited_ids"]
    else:
        # No X-ray tariffs are committed: cite real Bhopal facilities only, never invented price ids
        assert b_hi["resolved_district"] == "Bhopal"
        assert any(_facility_district().get(c) == "Bhopal" for c in b_hi["cited_ids"])
        _assert_cited_ids_are_real_and_in_district(b_hi["cited_ids"], "Bhopal")
    # AP view stays distinct from PA
    r_ap = client.post("/api/guide", json={"query": "chest x-ray AP and lateral cost", "locale": "en"})
    assert r_ap.json()["resolved_service"] == "XR_CHEST_AP_LAT"
    if not synthetic:
        _assert_cited_ids_are_real_and_in_district(r_ap.json()["cited_ids"], r_ap.json()["resolved_district"])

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


@pytest.mark.usefixtures("verified_catalog")
def test_ambiguous_xray_clarification_cites_only_real_records(client: TestClient):
    r = client.post("/api/guide", json={"query": "छाती का एक्स-रे कितने का है", "locale": "hi"})
    assert r.json()["action"] == "clarify_service"
    known = _known_citable_ids()
    assert all(c in known or c.startswith("CARD-") for c in r.json()["cited_ids"] or [])


@pytest.mark.usefixtures("verified_catalog")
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
    if client.get("/health").json()["data_mode"] == "synthetic_demo":
        assert audit["conflicting_snapshots"] == []
        assert audit["districts_covered"] == 2
        return
    costs = _data("MEDICAL_COSTS")
    expected_conflicts = sorted(
        p["procedure_id"] for p in costs
        if p["use_scope"] == "audit_only" or p.get("verification_status") == "conflicting_snapshots"
    )
    assert sorted(c["procedure_id"] for c in audit["conflicting_snapshots"]) == expected_conflicts
    # Missing-coordinate list is consistent with the served catalogue (counts change as coords are added)
    missing_ids = {m["hospital_id"] for m in audit["missing_coordinates"]}
    catalog = client.get("/api/catalog").json()["facilities"]
    geocoded = {f["hospital_id"] for f in catalog if f.get("latitude") is not None}
    assert missing_ids <= set(_facility_district())
    assert missing_ids.isdisjoint(geocoded)
    assert len(missing_ids) + len(geocoded) == len(catalog)
    assert audit["districts_covered"] == client.get("/health").json()["dataset_counts"]["districts_covered"]
    assert audit["retrieval_evaluation"]["safety"]["misses"] == 0
    assert all(p["passed"] or p.get("skipped") for p in audit["preference_flip_checks"])

    # Commercial export excludes unreviewed records (all committed rows are permission_not_confirmed)
    rexp = client.get("/api/admin/export", headers=_basic_header("auditor_test", "test-secret-pw-999"))
    assert rexp.status_code == 200
    assert rexp.json()["included_count"] == 0
    assert rexp.json()["excluded_count"] == len(costs)


def test_index_and_security_headers(client: TestClient):
    r = client.get("/")
    assert r.status_code == 200
    assert "Aarogyam" in r.text
    # The only admin entry point is the login-gated hospital dashboard link; the evidence audit is not linked
    assert r.text.count("admin.html") == 1
    assert 'href="/static/admin.html"' in r.text
    assert "audit.html" not in r.text
    assert "Admin Audit" not in r.text
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert "content-security-policy" in r.headers
    ra = client.get("/static/admin.html")
    assert ra.status_code == 200
    assert "Hospital Admin Dashboard" in ra.text
    # The dashboard's data APIs stay closed without a session
    assert client.get("/api/hadmin/me").status_code == 401
    assert client.get("/api/hadmin/hospitals").status_code == 401
    raud = client.get("/static/audit.html")
    assert raud.status_code == 200
    assert "Protected Evidence Audit" in raud.text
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


@pytest.mark.usefixtures("verified_catalog")
def test_smart_budget_optimizer(client: TestClient):
    # Bhopal MRI: BPL-JP has published tariffs, budget ₹2,000 covers the cheapest
    r = client.post(
        "/api/optimize",
        json={
            "budget_inr": 2000,
            "district": "Bhopal",
            "service_key": "MRI",
            "facility_preference": "any",
            "coverage_info": "pmjay_card",
            "age_years": 72,
            "household_category": "secc_bpl_aay",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["verified_options"]
    assert {o["hospital_id"] for o in body["verified_options"]} <= {p["hospital_id"] for p in _mri_records()}
    assert body["primary_estimate"] is not None
    assert body["primary_estimate"]["budget_delta"]["status"] in ("within_budget", "tight_or_partial", "shortfall")
    assert all(s["deducted_from_budget"] is False for s in body["relevant_schemes"])

    # Indore MRI MUST NOT leak Bhopal prices or Bhopal hospital IDs; unknown cost is never ₹0
    districts = _facility_district()
    for svc in ("MRI", "CBC"):
        ri = client.post(
            "/api/optimize",
            json={"budget_inr": 2000, "district": "Indore", "service_key": svc},
        )
        assert ri.status_code == 200
        bi = ri.json()
        for o in bi["verified_options"] + bi["alternative_providers"]:
            assert districts.get(o["hospital_id"]) == "Indore", o["hospital_id"]
        assert bi["city_benchmark"] is None
        assert not any((a.get("procedure_id") or "").startswith("BPL-") for a in bi["listing_alternatives"])
        if not any(p["district"] == "Indore" and p["service_key"] == svc for p in _data("MEDICAL_COSTS")):
            assert bi["primary_estimate"] is None

    # Surgical package + room_category MUST block room double-counting
    rp = client.post(
        "/api/optimize",
        json={"budget_inr": 25000, "district": "Bhopal", "service_key": "CATARACT", "room_category": "private", "stay_days": 2},
    )
    assert rp.status_code == 200
    bp = rp.json()
    assert bp["room_addon"] is None
    assert bp["room_blocked_reason"] is not None

    # Distance filter drops far geocoded facility without treating address-only as 0 km
    rd = client.post(
        "/api/optimize",
        json={
            "budget_inr": 1000,
            "district": "Bhopal",
            "service_key": "OPD",
            "max_distance_km": 5,
            "distances_km": {"BPL-BANSAL": 12.0, "BPL-RK": 2.0},
        },
    )
    assert rd.status_code == 200
    bd = rd.json()
    assert bd["distance_filtered_out_count"] >= 1
    assert bd["distance_unknown_count"] >= 1
    shown = bd["verified_options"] + bd["alternative_providers"]
    assert "BPL-BANSAL" not in {o["hospital_id"] for o in shown}
    assert all(o["distance_km"] is None or o["distance_km"] <= 5 for o in shown)
    assert not any(o["distance_km"] == 0 for o in shown)


@pytest.mark.usefixtures("verified_catalog")
def test_rule_based_scheme_matcher(client: TestClient):
    r = client.post(
        "/api/schemes/match",
        json={
            "state": "MP",
            "age_years": 72,
            "household_category": "secc_bpl_aay",
            "care_need": "senior_care",
            "existing_cover": "pmjay_card",
        },
    )
    assert r.status_code == 200
    matches = {m["scheme_id"]: m for m in r.json()["matches"]}
    assert matches["PMJAY_70"]["match_status"] == "possible_match"
    assert matches["MP_NIRAMAYAM"]["match_status"] == "possible_match"
    assert len(matches["PMJAY_70"]["application_steps_en"]) >= 2
    assert all(m["deducted_from_budget"] is False for m in matches.values())

    ro = client.post("/api/schemes/match", json={"state": "OTHER"})
    assert ro.status_code == 200
    mo = {m["scheme_id"]: m for m in ro.json()["matches"]}
    assert mo["MP_NIRAMAYAM"]["match_status"] == "outside_scope"
    assert mo["MP_RBSK"]["match_status"] == "outside_scope"

    rb = client.post("/api/schemes/match", json={"state": "MP"})
    assert rb.status_code == 200
    mb = {m["scheme_id"]: m for m in rb.json()["matches"]}
    assert mb["PMJAY_70"]["match_status"] == "verify_officially"


def test_medical_bill_analyzer_and_privacy(client: TestClient):
    rs = client.get("/api/bills/samples")
    assert rs.status_code == 200
    samples = rs.json()["samples"]
    assert len(samples) == 3

    # Duplicate + arithmetic mismatch
    r1 = client.post("/api/bills/analyze", json={"sample_id": "SYNTH-DUP-ARITH", "district": "Bhopal"})
    assert r1.status_code == 200
    b1 = r1.json()
    types1 = {f["type"] for f in b1["flags"]}
    assert "possible_duplicate" in types1
    assert "arithmetic_mismatch" in types1
    assert b1["is_synthetic_sample"] is True

    # Unexplained expense (no same-district CBC/X-ray tariff is committed, so no benchmark may be invented)
    r2 = client.post("/api/bills/analyze", json={"sample_id": "SYNTH-MISC-BENCH", "district": "Bhopal"})
    assert r2.status_code == 200
    b2 = r2.json()
    types2 = {f["type"] for f in b2["flags"]}
    assert "unexplained_expense" in types2
    real_urls = {p["source_url"] for p in _data("MEDICAL_COSTS")}
    for f in b2["flags"]:
        if f["type"] == "benchmark_diff":
            assert f["source_url"] in real_urls

    # Benchmark diff logic on a labelled same-district fixture, and no cross-district leakage
    from app.bill_analyzer import analyze_bill_text

    bench = copy.deepcopy(_mri_records()[0])
    bench.update(procedure_id="T-BPL-CBC", service_key="CBC", use_scope="city_scenario", hospital_id=None,
                 minimum_cost=200.0, typical_cost=250.0, maximum_cost=300.0)
    text = "CBC | 1 | 900 | 900\nTotal Payable: 900"
    in_bpl = analyze_bill_text(text, [bench], district="Bhopal")
    assert "benchmark_diff" in {f["type"] for f in in_bpl["flags"]}
    in_ind = analyze_bill_text(text, [bench], district="Indore")
    assert "benchmark_diff" not in {f["type"] for f in in_ind["flags"]}
    assert all(not i.get("benchmark_source_url") for i in in_ind["items"])

    # Clean balanced sample
    r3 = client.post("/api/bills/analyze", json={"sample_id": "SYNTH-CLEAN", "district": "Bhopal"})
    assert r3.status_code == 200
    assert r3.json()["flag_count"] == 0

    # PII redaction & zero accusatory wording
    raw_pii = (
        "Patient 9876543210 test@example.com 1234 5678 9012\n"
        "CBC | 1 | 300 | 300\n"
        "Total Payable: 300"
    )
    rp = client.post("/api/bills/analyze", json={"bill_text": raw_pii, "district": "Indore"})
    assert rp.status_code == 200
    bp = rp.json()
    assert bp["redacted_pii_count"] >= 3
    dump = str(bp).lower()
    for token in ("9876543210", "test@example.com", "1234 5678 9012"):
        assert token not in dump
    for bad_word in ("scam", "cheat", "fraudulent hospital", "dishonest"):
        assert bad_word not in dump
    # Indore bill must NOT cite Bhopal benchmarks
    for item in bp["items"]:
        assert not (item.get("benchmark_source_url") and "bhopal" in item["benchmark_source_url"].lower())

    # Unsupported upload extension rejected safely
    ru = client.post(
        "/api/bills/analyze",
        files={"file": ("malware.exe", b"MZ123", "application/octet-stream")},
    )
    assert ru.status_code == 422


def test_optimized_hero_webp_asset(client: TestClient):
    rw = client.get("/static/aarogyam-hero.webp")
    assert rw.status_code == 200
    assert len(rw.content) < 150_000


def test_care_plan_pdf_export_and_synthetic_bill_png(client: TestClient):
    rp = client.post(
        "/api/plan/report.pdf",
        json={
            "district": "Bhopal",
            "target_budget_inr": 1500,
            "items": [
                {"label": "OPD Consultation", "kind": "Visit", "dueISO": "2026-12-21", "plannedINR": 500, "actualINR": 500, "done": True},
                {"label": "CBC Lab Test", "kind": "Test", "dueISO": "2026-12-22", "plannedINR": 400, "actualINR": 0, "note": "Ask collection fee", "done": False},
            ],
        },
    )
    assert rp.status_code == 200
    assert rp.headers.get("content-type") == "application/pdf"
    assert rp.headers.get("cache-control") == "no-store"
    assert rp.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in rp.content
    assert b"OPD Consultation" in rp.content

    rpng = client.get("/api/bills/samples/SYNTH-DUP-ARITH.png")
    assert rpng.status_code == 200
    assert rpng.headers.get("content-type") == "image/png"
    assert rpng.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert client.get("/api/bills/samples/NO-SUCH.png").status_code == 404


def test_fresh_checkout_synthetic_all_modules(tmp_path):
    from app.bill_analyzer import analyze_bill_text
    from app.db import CatalogRepository, seed_database
    from app.optimizer import optimize_budget
    from app.schemes_engine import match_schemes

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    syn_db = tmp_path / "syn.sqlite3"
    info = seed_database(data_dir=empty_dir, db_path=syn_db)
    assert info["data_mode"] == "synthetic_demo"

    r = CatalogRepository(db_path=syn_db)
    opt = optimize_budget(
        budget_inr=1000,
        district="Bhopal",
        service_key="CBC",
        facilities=r.get_facilities(),
        prices=r.get_prices(),
        schemes=r.get_schemes(),
    )
    assert opt["inputs"]["district"] == "Bhopal"
    sch = match_schemes(r.get_schemes(), state="MP", age_years=72)
    assert len(sch["matches"]) == 1
    bill = analyze_bill_text("CBC | 1 | 300 | 300\nTotal Payable: 300", r.get_prices(), district="Bhopal")
    assert bill["item_count"] == 1
