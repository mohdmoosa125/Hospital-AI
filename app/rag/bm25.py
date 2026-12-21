"""Zero-dependency Okapi BM25 keyword retriever supporting English, Hindi (Devanagari), and Hinglish."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

TOKEN_RE = re.compile(r"[\w\u0900-\u097f]{2,}")


def tokenize_multilingual(text: str) -> list[str]:
    return TOKEN_RE.findall((text or "").lower())


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.docs: list[dict[str, Any]] = []
        self.doc_freqs: Counter[str] = Counter()
        self.term_freqs: list[Counter[str]] = []
        self.doc_lens: list[int] = []
        self.avgdl: float = 0.0

    def build(self, items: list[dict[str, Any]]) -> None:
        """Build index from items containing {'id', 'text', 'metadata', 'collection'}."""
        self.docs = list(items)
        self.doc_freqs = Counter()
        self.term_freqs = []
        self.doc_lens = []
        for it in self.docs:
            toks = tokenize_multilingual(it.get("text", ""))
            tf = Counter(toks)
            self.term_freqs.append(tf)
            self.doc_lens.append(len(toks))
            for tok in tf:
                self.doc_freqs[tok] += 1
        self.avgdl = (sum(self.doc_lens) / len(self.doc_lens)) if self.doc_lens else 0.0

    def search(
        self,
        query: str,
        *,
        top_k: int = 12,
        collections: set[str] | None = None,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.docs:
            return []
        q_toks = tokenize_multilingual(query)
        if not q_toks:
            return []

        n = len(self.docs)
        scored: list[tuple[float, dict[str, Any]]] = []
        for idx, doc in enumerate(self.docs):
            if collections and doc.get("collection") not in collections:
                continue
            if metadata_filter:
                meta = doc.get("metadata") or {}
                if any(str(meta.get(k, "")).lower() != str(v).lower() for k, v in metadata_filter.items() if v):
                    continue
            tf = self.term_freqs[idx]
            dl = self.doc_lens[idx]
            score = 0.0
            for qt in q_toks:
                f = tf.get(qt, 0)
                if f == 0:
                    continue
                df = self.doc_freqs.get(qt, 0)
                idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))
                denom = f + self.k1 * (1.0 - self.b + self.b * (dl / (self.avgdl or 1.0)))
                score += idf * ((f * (self.k1 + 1.0)) / denom)
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {**doc, "bm25_score": round(score, 4)}
            for score, doc in scored[:top_k]
        ]
