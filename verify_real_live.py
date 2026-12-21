"""End-to-end verification: confirm verified_local real data, native ChromaDB, and zero [SYNTHETIC] replies."""

from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    h = c.get("/health").json()
    print("HEALTH:", h["status"], "| data_mode:", h["data_mode"], "| is_synthetic:", h["is_synthetic"])
    print("COUNTS:", h["dataset_counts"])
    assert h["data_mode"] == "verified_local"
    assert h["is_synthetic"] is False

    rh = c.get("/api/rag/health").json()
    print("VECTOR_BACKEND:", rh["vector_store"]["backend"], "| TOTAL_CHUNKS:", rh["vector_store"]["total_chunks"])
    print("COLLECTIONS:", rh["vector_store"]["collections"])
    print("OPENROUTER_CONFIGURED:", rh["openrouter"]["configured"])
    assert rh["vector_store"]["backend"] == "chromadb"

    print("-" * 80)
    queries = [
        ("Find hospital near me", "en"),
        ("Hospitals in Jabalpur", "en"),
        ("Gwalior mein sarkari aspatal", "en"),
        ("Rewa district hospital", "en"),
        ("Ujjain hospital list", "en"),
        ("भोपाल में एमआरआई शुल्क कितना है", "hi"),
        ("What are the symptoms of dengue?", "en"),
    ]
    for q, loc in queries:
        r = c.post("/api/guide", json={"query": q, "locale": loc}).json()
        txt = str(r.get("approved_text") or "").replace("\n", " ")
        assert "SYNTHETIC" not in txt.upper(), f"Found SYNTHETIC in reply for {q}!"
        action = r.get("action")
        mode = r.get("mode")
        ncit = len(r.get("citations") or [])
        print(f"[{loc}] {q} -> action={action} mode={mode} cit={ncit}")
        print(f"    {txt[:160]}")

    print("-" * 80)
    print("ALL_REAL_DATA_VERIFIED_CHECKS_PASSED")
