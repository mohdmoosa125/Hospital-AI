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


# --------------------------------------------------------------------------- MVP additions
_TRACKING_PARAMS = re.compile(r"^(utm_[a-z]+|fbclid|gclid|ref|source|sessionid|sid)$", re.I)


def canonical_url(url: str) -> str:
    """Normalise a URL for duplicate detection (scheme, www, fragment, tracking params, trailing slash)."""
    from urllib.parse import parse_qsl, urlencode, urlparse

    if not url:
        return ""
    p = urlparse(url.strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/+$", "", p.path or "") or "/"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not _TRACKING_PARAMS.match(k)))
    return f"{host}{path}" + (f"?{query}" if query else "")


def normalized_text_hash(text: str) -> str:
    """Hash of whitespace/case-normalised text: catches the same content served from different files."""
    norm = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


class LedgerDuplicateIndex:
    """Duplicate index that persists across incremental runs.

    exact_sha256 / duplicate_url / exact_text  -> duplicate (rejected)
    near_duplicate_text (shingle Jaccard >= threshold) -> pending human review, never auto-deleted,
    because medically different documents (e.g. two dosage tables) can look similar.
    """

    def __init__(self, similarity_threshold: float = 0.90) -> None:
        self.similarity_threshold = similarity_threshold
        self.by_sha: dict[str, str] = {}
        self.by_url: dict[str, str] = {}
        self.by_text: dict[str, str] = {}
        self.shingles: list[tuple[str, set[str]]] = []

    def register(self, doc_id: str, *, sha256: str = "", url: str = "", text_hash: str = "", text: str = "") -> None:
        if sha256:
            self.by_sha.setdefault(sha256, doc_id)
        cu = canonical_url(url)
        if cu:
            self.by_url.setdefault(cu, doc_id)
        if text_hash:
            self.by_text.setdefault(text_hash, doc_id)
        sh = _shingles(text) if text and len(text) >= 40 else set()
        if sh:
            self.shingles.append((doc_id, sh))

    def check(self, *, sha256: str, url: str, text_hash: str, text: str) -> tuple[str | None, str | None]:
        if sha256 and sha256 in self.by_sha:
            return "exact_sha256", self.by_sha[sha256]
        cu = canonical_url(url)
        if cu and cu in self.by_url:
            return "duplicate_url", self.by_url[cu]
        if text_hash and text_hash in self.by_text:
            return "exact_text", self.by_text[text_hash]
        sh = _shingles(text) if text and len(text) >= 40 else set()
        if sh:
            for existing_id, existing_sh in self.shingles:
                if jaccard_similarity(sh, existing_sh) >= self.similarity_threshold:
                    return "near_duplicate_text", existing_id
        return None, None
