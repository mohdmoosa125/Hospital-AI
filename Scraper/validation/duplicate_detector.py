"""Exact SHA-256 and normalized shingle near-duplicate detector."""

from __future__ import annotations

import hashlib
import re


def _shingles(text: str, k: int = 5) -> set[str]:
    tokens = re.findall(r"[\w\u0900-\u097f]+", (text or "").lower())
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i : i + k]) for i in range(0, min(len(tokens) - k + 1, 800))}


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


class DuplicateDetector:
    def __init__(self, similarity_threshold: float = 0.90) -> None:
        self.similarity_threshold = similarity_threshold
        self._hashes: dict[str, str] = {}
        self._shingle_sets: list[tuple[str, set[str]]] = []

    def check_and_register(self, doc_id: str, file_sha256: str, text: str = "") -> tuple[bool, str | None, str | None]:
        """Return (is_duplicate, dup_kind, matched_doc_id)."""
        if file_sha256 in self._hashes:
            return True, "exact_sha256", self._hashes[file_sha256]

        sh = _shingles(text) if text and len(text) >= 40 else set()
        if sh:
            for existing_id, existing_sh in self._shingle_sets:
                if jaccard_similarity(sh, existing_sh) >= self.similarity_threshold:
                    return True, "near_duplicate_text", existing_id

        self._hashes[file_sha256] = doc_id
        if sh:
            self._shingle_sets.append((doc_id, sh))
        return False, None, None


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()
