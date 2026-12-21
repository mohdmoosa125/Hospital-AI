"""Unit and integration tests for RAG chunking, embeddings, ChromaDB, BM25, Hybrid RRF, OpenRouter, and safety."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.rag.bm25 import BM25Index
from app.rag.chunker import chunk_document_pages
from app.rag.embeddings import MultilingualHashEmbeddingProvider, cosine_sim, create_embedding_provider
from app.rag.multilingual import analyze_multilingual_query
from app.rag.retriever import HybridRetriever, reciprocal_rank_fusion
from app.rag.safety import sanitize_outbound_prompt, verify_grounded_answer
from app.rag.vector_store import COLLECTIONS, ChromaVectorStore
from app.services.llm.openrouter_client import OpenRouterGateway


def test_multilingual_query_analysis():
    q_h = analyze_multilingual_query("Indore mein MRI karwane ka kharcha kitna aayega?")
    assert q_h.detected_language == "hinglish"
    assert q_h.district == "Indore"
    assert "mri" in q_h.expanded_query and "cost" in q_h.expanded_query

    q_hi = analyze_multilingual_query("इंदौर में एमआरआई जांच का शुल्क कितना है?")
    assert q_hi.detected_language == "hi"
    assert q_hi.reply_locale == "hi"
    assert q_hi.district == "Indore"
    assert "mri" in q_hi.expanded_query

    q_en = analyze_multilingual_query("What is a Complete Blood Count CBC test?")
    assert q_en.detected_language == "en"
    assert "diagnostic_services" in q_en.preferred_collections


def test_structure_aware_chunker_preserves_tables_and_metadata():
    pages = [
        {
            "page_number": 3,
            "text": (
                "1. DIAGNOSTIC TARIFF\n"
                "Published diagnostic prices for outpatient testing in Bhopal.\n\n"
                "Test Name | Unit | Price INR\n"
                "Complete Blood Count (CBC) | test | 300\n"
                "MRI Brain Plain | scan | 1338\n"
                "Chest X-ray PA | view | 450\n"
            ),
        }
    ]
    chunks = chunk_document_pages(
        document_id="doc_test1",
        title="Bhopal Tariff Schedule",
        pages=pages,
        base_metadata={
            "organization": "District Hospital",
            "source_url": "https://bhopal.nic.in/tariff.pdf",
            "category": "pricing",
            "city": "Bhopal",
            "state": "Madhya Pradesh",
            "language": "en",
            "sha256": "abc123",
            "quality_score": 92.5,
            "license_status": "public_government",
        },
        target_tokens=60,
        overlap_tokens=15,
        max_tokens=100,
    )
    assert len(chunks) >= 1
    assert any(c.metadata["block_type"] == "table" and "1338" in c.text and "MRI Brain Plain" in c.text for c in chunks)
    for c in chunks:
        assert c.metadata["page_number"] == 3
        assert c.metadata["document_id"] == "doc_test1"
        assert c.metadata["source_url"] == "https://bhopal.nic.in/tariff.pdf"
        assert c.metadata["document_hash"] == "abc123"


def test_chromadb_crud_incremental_and_hybrid_rrf(tmp_path: Path):
    embedder = MultilingualHashEmbeddingProvider(dim=128)
    store = ChromaVectorStore(persist_dir=tmp_path / "chroma", embedding_provider=embedder)
    stats0 = store.stats()
    assert set(stats0["collections"].keys()) == set(COLLECTIONS)
    assert stats0["total_chunks"] == 0

    chunks = chunk_document_pages(
        document_id="doc_cbc",
        title="Complete Blood Count Guide",
        pages=[{"page_number": 1, "text": "Complete Blood Count (CBC) measures red blood cells, white blood cells, hemoglobin, and platelets."}],
        base_metadata={
            "organization": "MedlinePlus",
            "source_url": "https://medlineplus.gov/lab-tests/complete-blood-count-cbc/",
            "category": "diagnostics",
            "sha256": "hash_cbc_1",
            "quality_score": 95.0,
            "license_status": "public_domain",
        },
    )
    r_first = store.upsert_chunks("diagnostic_services", chunks, skip_unchanged=True)
    assert r_first["added"] == len(chunks) and r_first["skipped"] == 0

    # Incremental re-index skips unchanged hash
    r_second = store.upsert_chunks("diagnostic_services", chunks, skip_unchanged=True)
    assert r_second["added"] == 0 and r_second["skipped"] == len(chunks)

    # Hybrid retrieval finds CBC chunk via both vector + BM25
    hyb = HybridRetriever(store)
    hyb.refresh_bm25()
    res = hyb.retrieve("what does a cbc blood test measure?", top_k=3)
    assert len(res["citations"]) >= 1
    assert res["citations"][0]["document_id"] == "doc_cbc"
    assert res["citations"][0]["page_number"] == 1

    # Backup creates copy
    backup_path = store.backup_to(tmp_path / "backups")
    assert backup_path.is_dir()

    # Delete by document_id removes all chunks
    removed = store.delete_document("doc_cbc")
    assert removed == len(chunks)
    assert store.stats()["total_chunks"] == 0


def test_bm25_and_rrf_and_safety_checks():
    bm25 = BM25Index()
    bm25.build([
        {"id": "1", "collection": "medical_guidelines", "text": "HbA1c test measures average blood sugar over 3 months.", "metadata": {}},
        {"id": "2", "collection": "government_healthcare", "text": "Ayushman Bharat PM-JAY helpline 14555 cashless treatment.", "metadata": {}},
    ])
    hits = bm25.search("blood sugar hba1c", top_k=2)
    assert hits and hits[0]["id"] == "1"

    fused = reciprocal_rank_fusion([[{"id": "1", "vector_score": 0.9}], [{"id": "1", "bm25_score": 4.2}, {"id": "2", "bm25_score": 1.0}]])
    assert fused[0]["id"] == "1"

    scrubbed = sanitize_outbound_prompt("My Aadhaar 1234 5678 9012 phone 9876543210 email a@b.com")
    assert "1234" not in scrubbed and "9876543210" not in scrubbed and "a@b.com" not in scrubbed

    checked = verify_grounded_answer(
        "See https://medlineplus.gov/cbc and fake https://evil.example/x .",
        [{"source_url": "https://medlineplus.gov/cbc"}],
    )
    assert "https://evil.example/x" not in checked["answer"]
    assert "unverified_url_removed" in checked["warnings"]

    unsafe = verify_grounded_answer("I diagnose diabetes. Take 500 mg metformin.", [])
    assert unsafe["safe"] is False


def test_openrouter_gateway_retry_fallback_cache_and_tokens(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "primary/model")
    monkeypatch.setenv("OPENROUTER_FALLBACK_MODEL", "fallback/model")

    gw = OpenRouterGateway(max_retries=1)
    gw.min_interval_s = 0.0
    calls = {"n": 0}

    def fake_get(self, url, **kwargs):
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "primary/model", "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}, "pricing": {"prompt": "0", "completion": "0"}},
                    {"id": "fallback/model", "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}, "pricing": {"prompt": "0", "completion": "0"}},
                ]
            },
            request=httpx.Request("GET", "https://openrouter.ai/api/v1/models"),
        )

    def fake_post(self, url, json=None, **kwargs):
        calls["n"] += 1
        if json["model"] == "primary/model":
            return httpx.Response(429, json={"error": "rate limit"}, request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Grounded answer [1]."}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            },
            request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    monkeypatch.setattr(httpx.Client, "post", fake_post)

    res1 = gw.generate_grounded_answer(
        query="What is CBC?",
        citations=[{"title": "CBC Guide", "page_number": 1, "organization": "MedlinePlus", "source_url": "https://medlineplus.gov/", "snippet": "CBC measures blood cells."}],
    )
    assert res1.mode == "openrouter"
    assert res1.model == "fallback/model"
    assert res1.total_tokens == 30
    assert "Grounded answer [1]." in res1.text

    # Second identical call hits cache
    res2 = gw.generate_grounded_answer(
        query="What is CBC?",
        citations=[{"title": "CBC Guide", "page_number": 1, "organization": "MedlinePlus", "source_url": "https://medlineplus.gov/", "snippet": "CBC measures blood cells."}],
    )
    assert res2.cached is True
    assert gw.usage_stats["cache_hits"] == 1


def test_embedding_provider_auto_and_similarity():
    emb = create_embedding_provider("onnx_minilm")
    vecs = emb.embed(["complete blood count test", "cbc blood lab test", "hospital insurance policy claim"])
    assert len(vecs) == 3 and len(vecs[0]) == emb.dim
    assert cosine_sim(vecs[0], vecs[1]) > cosine_sim(vecs[0], vecs[2])


def test_rag_api_endpoints():
    from app.main import app

    with TestClient(app) as client:
        rh = client.get("/api/rag/health")
        assert rh.status_code == 200
        body = rh.json()
        assert body["rag_ready"] is True
        assert body["vector_store"]["total_chunks"] > 0

        rs = client.post("/api/rag/search", json={"query": "Indore mein CBC test ka kharcha kitna hai", "locale": "en", "top_k": 3})
        assert rs.status_code == 200
        sbody = rs.json()
        assert sbody["detected_language"] == "hinglish"
        assert len(sbody["citations"]) >= 1

        # Admin protection on /api/rag/index
        ri = client.post("/api/rag/index")
        assert ri.status_code in (401, 503)
