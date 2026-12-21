from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    h = c.get("/health").json()
    print("HEALTH:", h["status"], "| data_mode:", h["data_mode"])
    rh = c.get("/api/rag/health").json()
    print("RAG_TOTAL_CHUNKS:", rh["vector_store"]["total_chunks"])
    print("RAG_COLLECTIONS:", rh["vector_store"]["collections"])
    print("OPENROUTER_CONFIGURED:", rh["openrouter"]["configured"])
    print("-" * 80)

    queries = [
        ("en", "What is a hemoglobin A1c HbA1c test and why is it done?"),
        ("en", "WHO facts on dengue and severe dengue symptoms"),
        ("en", "Bansal Hospital cardiology department Bhopal"),
        ("en", "health insurance and financial assistance patient rights"),
        ("hinglish", "Indore mein MRI karwane ka kharcha kitna aayega?"),
        ("hi", "भोपाल में हड्डी रोग विभाग और अस्पताल"),
        ("hi", "सीबीसी जांच क्या होती है"),
        ("mr", "रुग्णालयात रक्त तपासणी कशी होते?"),
        ("bn", "ডায়াবেটিস পরীক্ষা ও হাসপাতাল"),
        ("ta", "நீரிழிவு பரிசோதனை மருத்துவமனை"),
        ("te", "మధుమేహం పరీక్ష ఆసుపత్రి"),
        ("ur", "شوگر کا ٹیسٹ اور ہسپتال"),
    ]
    for loc, q in queries:
        r = c.post("/api/rag/search", json={"query": q, "locale": "hi" if loc == "hi" else "en", "top_k": 2}).json()
        top = r["citations"][0] if r["citations"] else {}
        lang = r.get("detected_language")
        col = top.get("collection")
        title = str(top.get("title") or "")[:50]
        pg = top.get("page_number")
        print(f"[{loc}->{lang}] {col} | {title} (p.{pg})")

    print("-" * 80)
    for gq, gloc in [
        ("What are the symptoms of dengue?", "en"),
        ("What does an HbA1c test measure?", "en"),
        ("सीबीसी जांच क्या होती है", "hi"),
    ]:
        g = c.post("/api/guide", json={"query": gq, "locale": gloc}).json()
        preview = str(g.get("approved_text") or "").replace("\n", " ")[:180]
        print(f"GUIDE [{gloc}] action={g.get('action')} mode={g.get('mode')} citations={len(g.get('citations') or [])} | {preview}...")
