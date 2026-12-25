"""Hybrid retrieval engine: ChromaDB Vector Search + Okapi BM25 + RRF + Reranking + Source Verification."""

from __future__ import annotations

import re
from typing import Any

from .bm25 import BM25Index, tokenize_multilingual
from .multilingual import AnalyzedQuery, analyze_multilingual_query
from .vector_store import COLLECTIONS, ChromaVectorStore


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    *,
    k: int = 60,
) -> list[dict[str, Any]]:
    scores: dict[str, float] = {}
    items: dict[str, dict[str, Any]] = {}
    for rlist in ranked_lists:
        for rank, item in enumerate(rlist, start=1):
            cid = str(item["id"])
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))
            if cid not in items:
                items[cid] = dict(item)
            else:
                # Merge scores from both retrievers
                for sk in ("vector_score", "bm25_score"):
                    if sk in item:
                        items[cid][sk] = item[sk]
    merged = []
    for cid, rrf in scores.items():
        obj = items[cid]
        obj["rrf_score"] = round(rrf, 5)
        merged.append(obj)
    merged.sort(key=lambda x: x["rrf_score"], reverse=True)
    return merged


def rerank_candidates(
    query: AnalyzedQuery,
    candidates: list[dict[str, Any]],
    *,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Lightweight transparent cross-feature reranker (lexical overlap + phrase + district + authority + quality)."""
    q_toks = set(tokenize_multilingual(query.expanded_query))
    raw_lower = query.normalized_query.lower()

    # Canonicalize spaced hospital acronyms (e.g. "ab hospital" <-> "a b hospital", "jp hospital")
    q_compact = re.sub(r"\s+", " ", raw_lower).strip()
    q_no_space_ab = q_compact.replace("ab hospital", "a b hospital")

    scored: list[dict[str, Any]] = []
    for c in candidates:
        text = str(c.get("text") or "")
        meta = c.get("metadata") or {}
        title_l = str(meta.get("document_title") or "").lower()
        hosp_l = str(meta.get("hospital_name") or "").lower()
        d_toks = set(tokenize_multilingual(text + " " + title_l + " " + str(meta.get("section", ""))))
        overlap = (len(q_toks & d_toks) / max(1, len(q_toks))) if q_toks else 0.0

        phrase_bonus = 0.0
        if len(raw_lower) >= 6 and raw_lower in text.lower():
            phrase_bonus = 0.15
        elif query.service_key and query.service_key.lower().replace("_", " ") in text.lower():
            phrase_bonus = 0.10

        # Strong exact hospital-name match boost so "AB Hospital", "JP Hospital", "Bansal Hospital" always rank #1
        hospital_bonus = 0.0
        for h_alias, h_target in (
            ("ab hospital", "a b hospital"),
            ("a b hospital", "a b hospital"),
            ("a.b. hospital", "a b hospital"),
            ("jp hospital", "jai prakash"),
            ("jai prakash", "jai prakash"),
            ("hamidia", "hamidia"),
            ("aiims", "aiims bhopal"),
            ("bansal hospital", "bansal hospital"),
            ("chirayu", "chirayu"),
            ("noble hospital", "noble multispeciality"),
            ("narmada hospital", "narmada hospital"),
            ("jk hospital", "j.k. hospital"),
            ("j.k. hospital", "j.k. hospital"),
            ("peoples hospital", "people's hospital"),
            ("people's hospital", "people's hospital"),
        ):
            if (h_alias in q_compact or h_alias in q_no_space_ab) and (h_target in title_l or h_target in hosp_l):
                hospital_bonus = 0.45
                if "opd schedule, doctors" in title_l:
                    hospital_bonus += 0.15
                break

        city_bonus = 0.0
        if query.district:
            meta_city = str(meta.get("city") or "").lower()
            if meta_city == query.district.lower() or query.district.lower() in text.lower():
                city_bonus = 0.12

        col_bonus = 0.08 if c.get("collection") in query.preferred_collections else 0.0
        authority = float(meta.get("authority_score") or 0.75)
        quality_norm = min(1.0, float(meta.get("quality_score") or 70.0) / 100.0)
        vec_s = float(c.get("vector_score") or 0.0)
        rrf_norm = min(1.0, float(c.get("rrf_score") or 0.0) * 30.0)

        final = (
            0.30 * rrf_norm
            + 0.25 * overlap
            + 0.15 * vec_s
            + 0.10 * authority
            + 0.07 * quality_norm
            + phrase_bonus
            + hospital_bonus
            + city_bonus
            + col_bonus
        )
        out = dict(c)
        out["rerank_score"] = round(final, 4)
        out["source_verified"] = bool(_http_only(meta.get("source_url")) and meta.get("document_id"))
        scored.append(out)

    scored.sort(key=lambda x: x["rerank_score"], reverse=True)
    return scored[:top_k]



def _http_only(url):
    """Only real web links are shown as sources (never placeholders such as file names)."""
    u = str(url or "")
    return u if u.startswith(("http://", "https://")) else None

class HybridRetriever:
    """Combines ChromaDB vector search + BM25 + metadata filters + RRF + reranking."""

    def __init__(self, store: ChromaVectorStore, *, cache_size: int = 256) -> None:
        self.store = store
        self.bm25 = BM25Index()
        self._bm25_ready = False
        self._cache_size = cache_size
        self._cache: dict[tuple, dict[str, Any]] = {}

    def refresh_bm25(self) -> int:
        items = self.store.export_all_for_bm25()
        self.bm25.build(items)
        self._bm25_ready = True
        self._cache.clear()
        return len(items)

    def retrieve(
        self,
        raw_query: str,
        *,
        locale: str = "en",
        district: str | None = None,
        collections: list[str] | None = None,
        top_k: int = 5,
        candidate_k: int = 10,
    ) -> dict[str, Any]:
        if not self._bm25_ready:
            self.refresh_bm25()

        cache_key = (raw_query.strip().lower(), locale, (district or "").lower(), tuple(collections or ()), top_k)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        analyzed = analyze_multilingual_query(raw_query, requested_locale=locale)
        if district and not analyzed.district:
            analyzed.district = district

        # Fast path: search preferred collections first (2-3 instead of all 7); fall back if sparse
        target_cols = collections or (analyzed.preferred_collections if analyzed.preferred_collections else list(COLLECTIONS))
        vec_hits = self.store.query(analyzed.expanded_query, collections=target_cols, top_k=candidate_k)
        bm25_hits = self.bm25.search(analyzed.expanded_query, top_k=candidate_k, collections=set(target_cols))
        if len(vec_hits) + len(bm25_hits) < top_k and collections is None and len(target_cols) < len(COLLECTIONS):
            vec_hits = self.store.query(analyzed.expanded_query, collections=list(COLLECTIONS), top_k=candidate_k)
            bm25_hits = self.bm25.search(analyzed.expanded_query, top_k=candidate_k, collections=set(COLLECTIONS))

        fused = reciprocal_rank_fusion([vec_hits, bm25_hits], k=60)
        ranked = rerank_candidates(analyzed, fused, top_k=top_k)

        citations = [
            {
                "chunk_id": r["id"],
                "document_id": (r.get("metadata") or {}).get("document_id"),
                "title": (r.get("metadata") or {}).get("document_title"),
                "organization": (r.get("metadata") or {}).get("organization"),
                "source_url": _http_only((r.get("metadata") or {}).get("source_url")),
                "page_number": (r.get("metadata") or {}).get("page_number"),
                "section": (r.get("metadata") or {}).get("section"),
                "collection": r.get("collection"),
                "language": (r.get("metadata") or {}).get("language"),
                "verification_status": (r.get("metadata") or {}).get("verification_status"),
                "license_status": (r.get("metadata") or {}).get("license_status"),
                "rerank_score": r.get("rerank_score"),
                "vector_score": r.get("vector_score"),
                "bm25_score": r.get("bm25_score"),
                "snippet": re.sub(r"\s+", " ", str(r.get("text") or ""))[:320],
            }
            for r in ranked
        ]

        out = {
            "query": raw_query,
            "detected_language": analyzed.detected_language,
            "reply_locale": analyzed.reply_locale,
            "expanded_query": analyzed.expanded_query,
            "inferred_intent": analyzed.inferred_intent,
            "resolved_district": analyzed.district,
            "resolved_service": analyzed.service_key,
            "resolved_specialty": analyzed.specialty,
            "budget_inr": analyzed.budget_inr,
            "vector_hit_count": len(vec_hits),
            "bm25_hit_count": len(bm25_hits),
            "results": ranked,
            "citations": citations,
        }
        if len(self._cache) >= self._cache_size:
            self._cache.pop(next(iter(self._cache)))
        self._cache[cache_key] = out
        return out
