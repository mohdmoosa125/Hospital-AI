import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.bill_analyzer import is_ocr_available
from app.services.llm import openrouter_client as gateway


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as api:
        if api.get("/health").json()["data_mode"] != "synthetic_demo":
            pytest.skip("public fixture scenarios")
        yield api


def test_navigation(client, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    def ask(query, **kwargs):
        return client.post("/api/guide", json=dict(query=query, **kwargs)).json()
    r = ask("I have knee pain when walking. Find an appropriate specialist in Bhopal.")
    assert r["resolved_specialty"] == "Orthopaedics" and "Bansal Hospital" in r["approved_text"]
    assert "Indore" not in r["approved_text"]
    assert ask("knee pain")["action"] == "clarify"
    assert "Indore" in ask("Indore", previous_specialty="Orthopaedics")["approved_text"]
    assert "Indore" in ask("इंदौर घुटने में दर्द", locale="hi")["approved_text"]
    assert ask("chest pain and knee pain in Bhopal")["action"] == "emergency"
    assert "₹" not in ask("knee pain in Gwalior")["approved_text"]


@pytest.mark.parametrize("city,service,limit,winner", [
    ("BPL", "OPD", 420, "02"), ("IND", "OPD", 400, "02"), ("BPL", "CBC", 255, "01")
])
def test_ranking(client, city, service, limit, winner):
    ids = [f"SYN-{city}-0{i}" for i in range(1, 4)]
    r = client.post("/api/compare", json=dict(hospital_ids=ids, service_key=service, budget_cap_inr=limit))
    rows = r.json()["confirmed_evidence"]
    assert len(rows) == 3 and rows[0]["hospital_id"].endswith(winner)
    assert all(row["price_options"][0]["confidence"] == "synthetic" for row in rows)


def test_total(client):
    lines = [dict(procedure_id="SYN-BPL-01-" + s) for s in ["OPD", "CBC", "FOLLOW_UP"]]
    r = client.post("/api/estimate", json=dict(lines=lines, hospital_id="SYN-BPL-01"))
    assert r.json()["subtotal"]["min"] == r.json()["subtotal"]["max"] == 950


def test_report(client, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    url = "/api/medical-documents/summarize"
    headers = {"Content-Type": "application/pdf", "X-Sample-Consent": "yes"}
    assert client.post(url).status_code == 403
    assert client.post(url, headers=headers, content=b"bad").status_code == 422
    assert client.post(url, headers=headers, content=b"x"*2097153).status_code == 413
    pdf = client.get("/static/sample-cbc.pdf").content
    response = client.post(url, headers=headers, content=pdf)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert [r["term"] for r in response.json()["rows"]] == ["Haemoglobin", "WBC", "Platelets"]
    assert "patient data" not in response.text


@pytest.mark.skipif(not is_ocr_available(), reason="Tesseract missing")
def test_scan(client):
    img = Image.new("RGB", (1000, 400), "white")
    ImageDraw.Draw(img).text((50, 50), "Hemoglobin 13 g/dL\nPlatelets 250000", font=ImageFont.load_default(size=54), fill="black")
    data = io.BytesIO()
    img.save(data, format="PDF", resolution=144)
    r = client.post("/api/medical-documents/summarize", content=data.getvalue(),
                    headers={"Content-Type":"application/pdf","X-Sample-Consent":"yes"})
    assert r.status_code == 200 and "250000" in r.text


def test_offline(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    def timeout(*args, **kwargs):
        raise gateway.httpx.ReadTimeout("offline")
    monkeypatch.setattr(gateway.httpx.Client, "get", timeout)
    assert gateway.choose("blood_count", ["A","B"]) == ("A", "deterministic_demo")


def test_catalog_scoping(client):
    catalog = client.get("/api/catalog").json()
    assert len(catalog["specialties"]) >= 5
    assert len(catalog["districts"]) == 55
    for city in ("Bhopal", "Indore"):
        rows = [f for f in catalog["facilities"] if f["district"] == city]
        assert len(rows) == (7 if city == "Bhopal" else 3) and all("SYNTHETIC" in f["hospital_name"] for f in rows)
    invalid = dict(location="Indore, Madhya Pradesh", strict=True, lines=[dict(procedure_id="SYN-BPL-CBC")])
    assert client.post("/api/estimate", json=invalid).status_code == 422
    assert client.post("/api/estimate", json={"lines":[{"procedure_id":"SYN-BPL-CBC","qty":0}]}).status_code == 422
    assert client.post("/api/compare", json={"hospital_ids":["SYN-BPL-01"]}).status_code == 422


@pytest.mark.parametrize("status,answer", [(429, "1"), (200, "1"), (200, "unsafe free text")])
def test_gateway_selection(monkeypatch, status, answer):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")  # independent of a local Ollama .env
    monkeypatch.setattr(gateway.time, "sleep", lambda _: None)
    def models(self, url):
        data = [{"id":"demo", "architecture":{"input_modalities":["text"],"output_modalities":["text"]},
                 "pricing":{"prompt":"0", "completion":"0"}}]
        return gateway.httpx.Response(200, json={"data":data}, request=gateway.httpx.Request("GET", self.base_url))
    def completion(self, url, json):
        assert json["model"] == "demo"
        payload = {"choices":[{"message":{"content":answer}}]}
        return gateway.httpx.Response(status, json=payload, request=gateway.httpx.Request("POST", self.base_url))
    monkeypatch.setattr(gateway.httpx.Client, "get", models)
    monkeypatch.setattr(gateway.httpx.Client, "post", completion)
    expected = ("B","openrouter") if status == 200 and answer == "1" else ("A","deterministic_demo")
    assert gateway.choose("blood_count", ["A", "B"]) == expected

def test_public_bhopal_directory(client):
    def ask(q, **context):
        return client.post("/api/guide", json=dict(query=q, **context)).json()
    listing = ask("Find hospital near me", previous_district="Bhopal")
    assert "Hamidia Hospital" in listing["approved_text"]
    assert "SYNTHETIC" not in str(listing)
    assert ask("Hospitals near Shahpura")["hospital_cards"][0]["name"] == "Bansal Hospital"
    ranked = ask("Find hospital near me", distances_km={"BPL-national":1.2,"BPL-bansal":4.2})
    assert ranked["hospital_cards"][0]["id"] == "BPL-national"
    jp = ask("brain MRI price in this hospital", previous_hospitals=["BPL-jp"], previous_intent="bhopal_directory")
    assert "₹1,338" in jp["approved_text"] and "2025" in jp["approved_text"]
    assert "unconfirmed" in ask("MRI at National Hospital")["approved_text"]
