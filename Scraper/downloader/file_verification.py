"""File integrity, magic-byte inspection, and SHA-256 hashing."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

PDF_MAGIC = b"%PDF-"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_kind(path: Path, data_head: bytes | None = None) -> str:
    head = data_head if data_head is not None else path.read_bytes()[:64]
    if head.startswith(PDF_MAGIC):
        return "pdf"
    stripped = head.lstrip().lower()
    if stripped.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
        return "html"
    if stripped.startswith((b"<?xml", b"<urlset", b"<sitemapindex")):
        return "xml"
    if stripped.startswith((b"{", b"[")):
        return "json"
    suffix = path.suffix.lower().lstrip(".")
    return suffix or "unknown"


def verify_file_integrity(path: Path, *, max_size_bytes: int = 100 * 1024 * 1024) -> dict[str, Any]:
    if not path.is_file():
        return {"valid": False, "reason": "file_missing", "size_bytes": 0}
    size = path.stat().st_size
    if size == 0:
        return {"valid": False, "reason": "empty_file", "size_bytes": 0}
    if size > max_size_bytes:
        return {"valid": False, "reason": "exceeds_max_size", "size_bytes": size}
    with path.open("rb") as f:
        head = f.read(128)
    kind = detect_kind(path, head)
    digest = sha256_file(path)
    return {
        "valid": True,
        "reason": "ok",
        "size_bytes": size,
        "kind": kind,
        "sha256": digest,
    }
