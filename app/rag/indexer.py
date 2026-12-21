"""Indexing pipeline: strictly reads ONLY data/final/ + approved catalog DB -> chunks -> ChromaDB."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .chunker import ChunkRecord, chunk_document_pages
from .vector_store import CATEGORY_TO_COLLECTION, ChromaVectorStore

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
FINAL_DIR = BASE_DIR / "data" / "final"
PROCESSED_DIR = BASE_DIR / "data" / "processed"


def _save_chunks_jsonl(chunks: list[ChunkRecord], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")


def index_final_documents(
    store: ChromaVectorStore,
    *,
    final_dir: Path = FINAL_DIR,
    processed_dir: Path = PROCESSED_DIR,
    target_tokens: int = 650,
    overlap_tokens: int = 110,
) -> dict[str, Any]:
    """Read strictly approved documents from data/final/metadata/ + extracted_text/ and index into ChromaDB."""
    meta_dir = final_dir / "metadata"
    text_dir = final_dir / "extracted_text"
    chunks_dir = processed_dir / "chunks"
    emb_meta_dir = processed_dir / "embeddings_metadata"
    rep_dir = processed_dir / "processing_reports"
    for d in (chunks_dir, emb_meta_dir, rep_dir):
        d.mkdir(parents=True, exist_ok=True)

    docs_indexed = 0
    chunks_added = 0
    chunks_skipped = 0
    total_chunks = 0
    by_collection: dict[str, int] = {}

    if not meta_dir.is_dir():
        return {"documents_indexed": 0, "total_chunks": 0, "added": 0, "skipped": 0, "by_collection": {}}

    for mfile in sorted(meta_dir.glob("*.json")):
        meta = json.loads(mfile.read_text(encoding="utf-8"))
        if meta.get("decision") != "approved":
            # Hard safety gate: never index unapproved documents
            continue
        doc_id = str(meta["document_id"])
        tfile = text_dir / f"{doc_id}.json"
        if not tfile.is_file():
            continue
        extracted = json.loads(tfile.read_text(encoding="utf-8"))
        pages = extracted.get("pages") or []
        chunks = chunk_document_pages(
            document_id=doc_id,
            title=str(meta.get("title") or doc_id),
            pages=pages,
            base_metadata=meta,
            target_tokens=target_tokens,
            overlap_tokens=overlap_tokens,
        )
        if not chunks:
            continue

        _save_chunks_jsonl(chunks, chunks_dir / f"{doc_id}.jsonl")
        cat = str(meta.get("category") or "government")
        col_name = CATEGORY_TO_COLLECTION.get(cat, "government_healthcare")
        res = store.upsert_chunks(col_name, chunks, skip_unchanged=True)
        docs_indexed += 1
        total_chunks += len(chunks)
        chunks_added += res["added"]
        chunks_skipped += res["skipped"]
        by_collection[col_name] = by_collection.get(col_name, 0) + len(chunks)

    report = {
        "indexed_at": datetime.now(timezone.utc).isoformat(),
        "documents_indexed": docs_indexed,
        "total_chunks": total_chunks,
        "added": chunks_added,
        "skipped": chunks_skipped,
        "by_collection": by_collection,
        "embedding_model": store.embedder.name,
        "embedding_version": store.embedder.version,
        "embedding_dim": store.embedder.dim,
        "store_stats": store.stats(),
    }
    (emb_meta_dir / "latest_index_metadata.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (rep_dir / "indexing_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def index_structured_catalog(store: ChromaVectorStore, repo) -> dict[str, Any]:
    """Index structured SQLite catalog summaries (facilities, prices, schemes) into ChromaDB for semantic recall."""
    facilities = repo.get_facilities()
    prices = repo.get_prices()
    schemes = repo.get_schemes()
    data_mode = repo.get_data_mode()
    today = datetime.now(timezone.utc).date().isoformat()

    fac_chunks: list[ChunkRecord] = []
    fac_map = {f["hospital_id"]: f for f in facilities}
    for f in facilities:
        hid = f["hospital_id"]
        specs = ", ".join(f.get("specialties") or [])
        facs = ", ".join(f.get("facilities") or [])
        docs = ", ".join(f"{d.get('name')} ({d.get('specialty')})" for d in (f.get("doctors") or []))
        text = (
            f"Hospital: {f['hospital_name']} | District: {f.get('district', '')} | "
            f"Category: {f.get('category', '')} | Address: {f.get('address', '')} | "
            f"Specialties: {specs or 'Not listed'} | Facilities: {facs or 'Not listed'}"
            + (f" | Doctors: {docs}" if docs else "")
        )
        fac_chunks.append(
            ChunkRecord(
                chunk_id=f"cat_fac_{hid}",
                document_id=f"catalog_{hid}",
                text=text,
                token_estimate=max(1, len(text) // 4),
                metadata={
                    "chunk_id": f"cat_fac_{hid}",
                    "document_id": f"catalog_{hid}",
                    "document_title": f["hospital_name"],
                    "organization": f["hospital_name"],
                    "source_url": str(f.get("source_url") or ""),
                    "page_number": 1,
                    "section": "Hospital Profile",
                    "block_type": "catalog",
                    "category": "hospitals",
                    "hospital_name": f["hospital_name"],
                    "city": str(f.get("district") or ""),
                    "state": "Madhya Pradesh",
                    "language": "en",
                    "publication_date": today,
                    "download_date": today,
                    "document_hash": f"cat_{data_mode}_{hid}",
                    "quality_score": 85.0 if data_mode == "verified_local" else 60.0,
                    "license_status": "synthetic_demo" if data_mode == "synthetic_demo" else "catalog_reference",
                    "verification_status": data_mode,
                    "authority_score": 0.90 if data_mode == "verified_local" else 0.70,
                },
            )
        )

    price_chunks: list[ChunkRecord] = []
    for p in prices:
        if p.get("use_scope") == "audit_only":
            continue
        pid = p["procedure_id"]
        mn, typ, mx = p.get("minimum_cost"), p.get("typical_cost"), p.get("maximum_cost")
        cost_str = f"₹{typ}" if typ is not None else (f"₹{mn}–₹{mx}" if mn is not None and mx is not None else "Unknown")
        hname = fac_map.get(p.get("hospital_id") or "", {}).get("hospital_name", p.get("provider_name") or "")
        text = (
            f"Service: {p['procedure_name']} ({p['service_key']}) | Price: {cost_str} per {p['unit']} | "
            f"Scope: {p['use_scope']} | District: {p.get('district') or p.get('location')} | "
            f"Provider: {hname or 'City reference'} | Status: {p.get('verification_status', '')}"
        )
        price_chunks.append(
            ChunkRecord(
                chunk_id=f"cat_price_{pid}",
                document_id=f"catalog_price_{pid}",
                text=text,
                token_estimate=max(1, len(text) // 4),
                metadata={
                    "chunk_id": f"cat_price_{pid}",
                    "document_id": f"catalog_price_{pid}",
                    "document_title": p["procedure_name"],
                    "organization": hname or "Aarogyam Catalog",
                    "source_url": str(p.get("source_url") or ""),
                    "page_number": 1,
                    "section": p["use_scope"],
                    "block_type": "pricing",
                    "category": "pricing",
                    "hospital_name": hname,
                    "city": str(p.get("district") or ""),
                    "state": "Madhya Pradesh",
                    "language": "en",
                    "publication_date": str(p.get("source_date") or ""),
                    "download_date": today,
                    "document_hash": f"price_{data_mode}_{pid}_{cost_str}",
                    "quality_score": 85.0 if data_mode == "verified_local" else 60.0,
                    "license_status": "synthetic_demo" if data_mode == "synthetic_demo" else "catalog_reference",
                    "verification_status": str(p.get("verification_status") or data_mode),
                    "authority_score": 0.88 if data_mode == "verified_local" else 0.70,
                },
            )
        )

    scheme_chunks: list[ChunkRecord] = []
    for s in schemes:
        sid = s["scheme_id"]
        text = (
            f"Scheme: {s['scheme_name']} ({s['family']}) | Eligibility: {s.get('eligibility', '')} | "
            f"Coverage: {s.get('coverage', '')} | Next Step: {s.get('next_step', '')}"
        )
        scheme_chunks.append(
            ChunkRecord(
                chunk_id=f"cat_scheme_{sid}",
                document_id=f"catalog_scheme_{sid}",
                text=text,
                token_estimate=max(1, len(text) // 4),
                metadata={
                    "chunk_id": f"cat_scheme_{sid}",
                    "document_id": f"catalog_scheme_{sid}",
                    "document_title": s["scheme_name"],
                    "organization": "Government of India / Madhya Pradesh",
                    "source_url": str(s.get("verification_url") or ""),
                    "page_number": 1,
                    "section": "Government Scheme",
                    "block_type": "scheme",
                    "category": "government",
                    "hospital_name": "",
                    "city": "National",
                    "state": "ALL",
                    "language": "en",
                    "publication_date": str(s.get("source_date") or ""),
                    "download_date": today,
                    "document_hash": f"scheme_{data_mode}_{sid}",
                    "quality_score": 90.0 if data_mode == "verified_local" else 65.0,
                    "license_status": "public_government",
                    "verification_status": data_mode,
                    "authority_score": 0.95 if data_mode == "verified_local" else 0.75,
                },
            )
        )

    r1 = store.upsert_chunks("hospital_profiles", fac_chunks)
    r2 = store.upsert_chunks("hospital_pricing", price_chunks)
    r3 = store.upsert_chunks("government_healthcare", scheme_chunks)
    return {"facilities": r1, "prices": r2, "schemes": r3}
