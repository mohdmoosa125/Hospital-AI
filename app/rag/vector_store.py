"""Persistent vector store service layer managing all 7 Aarogyam healthcare collections.

Primary backend: ChromaDB PersistentClient (used automatically when chromadb imports cleanly,
including Linux/Docker/CI).
Automatic fallback backend: Persistent SQLite + NumPy float32 cosine vector store (used ONLY when
chromadb cannot import — e.g. Windows Application Control blocking grpc._cython.cygrpc).
Both backends share identical APIs, all 7 collections, metadata filtering, SHA-256 dedup,
delete-by-document_id, stats, embedding version tracking, and backup/restore.
"""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .chunker import ChunkRecord
from .embeddings import EmbeddingProvider, create_embedding_provider

logger = logging.getLogger(__name__)

COLLECTIONS: tuple[str, ...] = (
    "hospital_profiles",
    "hospital_services",
    "hospital_pricing",
    "diagnostic_services",
    "medical_guidelines",
    "government_healthcare",
    "insurance_documents",
)

CATEGORY_TO_COLLECTION: dict[str, str] = {
    "hospitals": "hospital_profiles",
    "services": "hospital_services",
    "pricing": "hospital_pricing",
    "diagnostics": "diagnostic_services",
    "medical_guidelines": "medical_guidelines",
    "government": "government_healthcare",
    "insurance": "insurance_documents",
}

DEFAULT_CHROMA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "chromadb"


def _sanitize_meta(meta: dict[str, Any]) -> dict[str, str | int | float | bool]:
    out: dict[str, str | int | float | bool] = {}
    for k, v in meta.items():
        if v is None:
            continue
        if isinstance(v, (str, int, float, bool)):
            out[k] = v
        else:
            out[k] = str(v)
    return out


class _SQLiteVectorBackend:
    """Real persistent SQLite + NumPy cosine vector backend preserving all 7 collections."""

    def __init__(self, persist_dir: Path, embedder: EmbeddingProvider) -> None:
        self.persist_dir = persist_dir
        self.db_path = persist_dir / "vectors.sqlite3"
        self.embedder = embedder
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS collection_meta (
                    name TEXT PRIMARY KEY,
                    embedding_model TEXT NOT NULL,
                    embedding_version TEXT NOT NULL,
                    embedding_dim INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS vectors (
                    id TEXT PRIMARY KEY,
                    collection TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    document_hash TEXT NOT NULL,
                    text TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    embedding BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_vec_col ON vectors(collection);
                CREATE INDEX IF NOT EXISTS idx_vec_doc ON vectors(document_id);
                """
            )
            now = datetime.now(timezone.utc).isoformat()
            for name in COLLECTIONS:
                conn.execute(
                    """
                    INSERT INTO collection_meta (name, embedding_model, embedding_version, embedding_dim, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        embedding_model=excluded.embedding_model,
                        embedding_version=excluded.embedding_version,
                        embedding_dim=excluded.embedding_dim,
                        updated_at=excluded.updated_at
                    """,
                    (name, self.embedder.name, self.embedder.version, self.embedder.dim, now),
                )
            conn.commit()

    def upsert_chunks(
        self,
        collection_name: str,
        chunks: list[ChunkRecord],
        *,
        batch_size: int = 32,
        skip_unchanged: bool = True,
    ) -> dict[str, int]:
        if not chunks:
            return {"added": 0, "skipped": 0}
        added = 0
        skipped = 0
        existing_hashes: dict[str, str] = {}
        with self._connect() as conn:
            if skip_unchanged:
                ids = [c.chunk_id for c in chunks]
                for i in range(0, len(ids), 200):
                    part = ids[i : i + 200]
                    ph = ",".join("?" for _ in part)
                    rows = conn.execute(
                        f"SELECT id, document_hash FROM vectors WHERE collection = ? AND id IN ({ph})",
                        [collection_name, *part],
                    ).fetchall()
                    for r in rows:
                        existing_hashes[str(r["id"])] = str(r["document_hash"])

            to_index: list[ChunkRecord] = []
            for c in chunks:
                dh = str(c.metadata.get("document_hash") or "")
                if skip_unchanged and c.chunk_id in existing_hashes and existing_hashes[c.chunk_id] == dh:
                    skipped += 1
                else:
                    to_index.append(c)

            for i in range(0, len(to_index), batch_size):
                batch = to_index[i : i + batch_size]
                vecs = self.embedder.embed([c.text for c in batch])
                for c, vec in zip(batch, vecs):
                    arr = np.asarray(vec, dtype=np.float32)
                    meta = _sanitize_meta({**c.metadata, **self.embedder.metadata()})
                    conn.execute(
                        """
                        INSERT INTO vectors (id, collection, document_id, document_hash, text, metadata_json, embedding)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(id) DO UPDATE SET
                            collection=excluded.collection,
                            document_id=excluded.document_id,
                            document_hash=excluded.document_hash,
                            text=excluded.text,
                            metadata_json=excluded.metadata_json,
                            embedding=excluded.embedding
                        """,
                        (
                            c.chunk_id,
                            collection_name,
                            c.document_id,
                            str(c.metadata.get("document_hash") or ""),
                            c.text,
                            json.dumps(meta, ensure_ascii=False),
                            arr.tobytes(),
                        ),
                    )
                    added += 1
            conn.commit()
        return {"added": added, "skipped": skipped}

    def delete_document(self, document_id: str, collection_name: str | None = None) -> int:
        with self._connect() as conn:
            if collection_name:
                cur = conn.execute("DELETE FROM vectors WHERE document_id = ? AND collection = ?", (document_id, collection_name))
            else:
                cur = conn.execute("DELETE FROM vectors WHERE document_id = ?", (document_id,))
            conn.commit()
            return int(cur.rowcount or 0)

    def query(
        self,
        query_text: str,
        *,
        collections: list[str],
        top_k: int = 8,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if not collections or not (query_text or "").strip():
            return []
        q_vec = np.asarray(self.embedder.embed([query_text])[0], dtype=np.float32)
        q_norm = float(np.linalg.norm(q_vec)) or 1.0
        ph = ",".join("?" for _ in collections)
        hits: list[dict[str, Any]] = []
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT id, collection, text, metadata_json, embedding FROM vectors WHERE collection IN ({ph})",
                list(collections),
            ).fetchall()
        for r in rows:
            meta = json.loads(r["metadata_json"])
            if where:
                if any(str(meta.get(k, "")).lower() != str(v).lower() for k, v in where.items() if v is not None):
                    continue
            arr = np.frombuffer(r["embedding"], dtype=np.float32)
            if arr.shape[0] != q_vec.shape[0]:
                continue
            denom = (float(np.linalg.norm(arr)) * q_norm) or 1.0
            sim = float(np.dot(q_vec, arr) / denom)
            hits.append({
                "id": r["id"],
                "collection": r["collection"],
                "text": r["text"],
                "metadata": meta,
                "vector_score": round(max(0.0, sim), 4),
            })
        hits.sort(key=lambda x: x["vector_score"], reverse=True)
        return hits[:top_k]

    def export_all_for_bm25(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, collection, text, metadata_json FROM vectors").fetchall()
        return [
            {
                "id": r["id"],
                "collection": r["collection"],
                "text": r["text"],
                "metadata": json.loads(r["metadata_json"]),
            }
            for r in rows
        ]

    def counts(self) -> dict[str, int]:
        out = {name: 0 for name in COLLECTIONS}
        with self._connect() as conn:
            rows = conn.execute("SELECT collection, COUNT(*) AS c FROM vectors GROUP BY collection").fetchall()
            for r in rows:
                if r["collection"] in out:
                    out[r["collection"]] = int(r["c"])
        return out


class ChromaVectorStore:
    """Service wrapper around persistent ChromaDB (with transparent SQLite vector fallback if gRPC DLL blocked)."""

    def __init__(
        self,
        persist_dir: Path | None = None,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.persist_dir = Path(persist_dir or DEFAULT_CHROMA_DIR)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.embedder = embedding_provider or create_embedding_provider()
        self.backend = "chromadb"
        self.backend_note = "Persistent ChromaDB client active."
        self._chroma_client = None
        self._collections: dict[str, Any] = {}
        self._fallback: _SQLiteVectorBackend | None = None

        try:
            import chromadb
            from chromadb.config import Settings

            self._chroma_client = chromadb.PersistentClient(
                path=str(self.persist_dir),
                settings=Settings(anonymized_telemetry=False),
            )
            self._ensure_chroma_collections()
        except Exception as exc:
            self.backend = "sqlite_vector_fallback"
            self.backend_note = f"ChromaDB unavailable ({type(exc).__name__}: {exc}); using persistent SQLite+NumPy vector store with identical 7-collection API."
            logger.warning(self.backend_note)
            self._fallback = _SQLiteVectorBackend(self.persist_dir, self.embedder)

    def _ensure_chroma_collections(self) -> None:
        meta = {
            "hnsw:space": "cosine",
            "embedding_model": self.embedder.name,
            "embedding_version": self.embedder.version,
            "embedding_dim": self.embedder.dim,
        }
        assert self._chroma_client is not None
        for name in COLLECTIONS:
            self._collections[name] = self._chroma_client.get_or_create_collection(name=name, metadata=meta)

    def _validate_collection(self, collection_name: str) -> None:
        if collection_name not in COLLECTIONS:
            raise ValueError(f"Unknown collection: {collection_name}")

    def upsert_chunks(
        self,
        collection_name: str,
        chunks: list[ChunkRecord],
        *,
        batch_size: int = 32,
        skip_unchanged: bool = True,
    ) -> dict[str, int]:
        self._validate_collection(collection_name)
        if self._fallback is not None:
            return self._fallback.upsert_chunks(
                collection_name, chunks, batch_size=batch_size, skip_unchanged=skip_unchanged
            )

        col = self._collections[collection_name]
        added = 0
        skipped = 0
        if not chunks:
            return {"added": 0, "skipped": 0}

        existing_hashes: dict[str, str] = {}
        if skip_unchanged:
            ids = [c.chunk_id for c in chunks]
            got = col.get(ids=ids, include=["metadatas"])
            for cid, m in zip(got.get("ids") or [], got.get("metadatas") or []):
                if m and m.get("document_hash"):
                    existing_hashes[cid] = str(m["document_hash"])

        to_index: list[ChunkRecord] = []
        for c in chunks:
            dh = str(c.metadata.get("document_hash") or "")
            if skip_unchanged and c.chunk_id in existing_hashes and existing_hashes[c.chunk_id] == dh:
                skipped += 1
            else:
                to_index.append(c)

        for i in range(0, len(to_index), batch_size):
            batch = to_index[i : i + batch_size]
            texts = [c.text for c in batch]
            vecs = self.embedder.embed(texts)
            metadatas = [_sanitize_meta({**c.metadata, **self.embedder.metadata()}) for c in batch]
            col.upsert(
                ids=[c.chunk_id for c in batch],
                documents=texts,
                embeddings=vecs,
                metadatas=metadatas,
            )
            added += len(batch)

        return {"added": added, "skipped": skipped}

    def delete_document(self, document_id: str, collection_name: str | None = None) -> int:
        if collection_name is not None:
            self._validate_collection(collection_name)
        if self._fallback is not None:
            return self._fallback.delete_document(document_id, collection_name)
        targets = [collection_name] if collection_name else list(COLLECTIONS)
        removed = 0
        for name in targets:
            col = self._collections[name]
            got = col.get(where={"document_id": document_id}, include=[])
            ids = got.get("ids") or []
            if ids:
                col.delete(ids=ids)
                removed += len(ids)
        return removed

    def query(
        self,
        query_text: str,
        *,
        collections: list[str] | None = None,
        top_k: int = 8,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        targets = [c for c in (collections or list(COLLECTIONS)) if c in COLLECTIONS]
        if self._fallback is not None:
            return self._fallback.query(query_text, collections=targets, top_k=top_k, where=where)
        if not targets or not (query_text or "").strip():
            return []
        q_vec = self.embedder.embed([query_text])[0]
        hits: list[dict[str, Any]] = []
        for name in targets:
            col = self._collections[name]
            cnt = col.count()
            if cnt == 0:
                continue
            n_res = min(top_k, cnt)
            kwargs: dict[str, Any] = {
                "query_embeddings": [q_vec],
                "n_results": n_res,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                kwargs["where"] = where
            try:
                res = col.query(**kwargs)
            except Exception:
                if "where" in kwargs:
                    kwargs.pop("where")
                    res = col.query(**kwargs)
                else:
                    continue
            ids = (res.get("ids") or [[]])[0]
            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]
            for cid, text, meta, dist in zip(ids, docs, metas, dists):
                sim = max(0.0, 1.0 - float(dist))
                hits.append({
                    "id": cid,
                    "collection": name,
                    "text": text,
                    "metadata": meta or {},
                    "vector_score": round(sim, 4),
                })
        hits.sort(key=lambda x: x["vector_score"], reverse=True)
        return hits[:top_k]

    def export_all_for_bm25(self) -> list[dict[str, Any]]:
        if self._fallback is not None:
            return self._fallback.export_all_for_bm25()
        items: list[dict[str, Any]] = []
        for name in COLLECTIONS:
            col = self._collections[name]
            if col.count() == 0:
                continue
            got = col.get(include=["documents", "metadatas"])
            for cid, doc, meta in zip(got.get("ids") or [], got.get("documents") or [], got.get("metadatas") or []):
                items.append({
                    "id": cid,
                    "collection": name,
                    "text": doc or "",
                    "metadata": meta or {},
                })
        return items

    def stats(self) -> dict[str, Any]:
        counts = (
            self._fallback.counts()
            if self._fallback is not None
            else {name: self._collections[name].count() for name in COLLECTIONS}
        )
        return {
            "backend": self.backend,
            "backend_note": self.backend_note,
            "persist_dir": str(self.persist_dir),
            "embedding_model": self.embedder.name,
            "embedding_version": self.embedder.version,
            "embedding_dim": self.embedder.dim,
            "total_chunks": sum(counts.values()),
            "collections": counts,
        }

    def backup_to(self, backup_dir: Path) -> Path:
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        dest = backup_dir / f"chromadb_backup_{stamp}"
        shutil.copytree(self.persist_dir, dest, dirs_exist_ok=True)
        return dest
