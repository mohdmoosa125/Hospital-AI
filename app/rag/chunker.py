"""Structure-aware chunking preserving headings, page numbers, tables, and full provenance."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

HEADING_LINE_RE = re.compile(
    r"^(?:#{1,6}\s+.+|\d+(?:\.\d+){0,3}\.?\s+[A-Z][^\n]{2,90}|[A-Z][A-Z0-9\s,&/()-]{4,75})$"
)
TABLE_LINE_RE = re.compile(r"(?:\|.*\|)|(?:\t.+\t)|(?:\s{2,}(?:₹|Rs\.?|INR)?\s*\d[\d,]*)")


def approx_tokens(text: str) -> int:
    """Fast deterministic token estimator (~4 chars per token for mixed EN/HI)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass
class ChunkRecord:
    chunk_id: str
    document_id: str
    text: str
    token_estimate: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "text": self.text,
            "token_estimate": self.token_estimate,
            "metadata": self.metadata,
        }


def _split_blocks(page_text: str) -> list[tuple[str, str, str]]:
    """Return list of (section_heading, block_type, block_text)."""
    blocks: list[tuple[str, str, str]] = []
    current_section = "General"
    buffer: list[str] = []
    buf_type = "prose"

    def _flush() -> None:
        nonlocal buffer, buf_type
        if buffer:
            joined = "\n".join(buffer).strip()
            if joined:
                blocks.append((current_section, buf_type, joined))
        buffer = []
        buf_type = "prose"

    for raw_line in (page_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            _flush()
            continue
        if len(line) <= 95 and HEADING_LINE_RE.match(line) and not TABLE_LINE_RE.search(line):
            _flush()
            current_section = re.sub(r"^#{1,6}\s+", "", line).strip()[:120]
            continue
        is_tbl = bool(TABLE_LINE_RE.search(line))
        if is_tbl and buf_type != "table" and buffer:
            _flush()
            buf_type = "table"
        elif is_tbl:
            buf_type = "table"
        elif not is_tbl and buf_type == "table":
            _flush()
            buf_type = "prose"
        buffer.append(line)

    _flush()
    return blocks


def chunk_document_pages(
    *,
    document_id: str,
    title: str,
    pages: list[dict[str, Any]],
    base_metadata: dict[str, Any],
    target_tokens: int = 650,
    overlap_tokens: int = 110,
    max_tokens: int = 900,
) -> list[ChunkRecord]:
    """Chunk validated extracted pages with heading context, table preservation, and overlap."""
    target_chars = target_tokens * 4
    overlap_chars = overlap_tokens * 4
    max_chars = max_tokens * 4

    chunks: list[ChunkRecord] = []
    chunk_idx = 0

    def _emit(text: str, page_num: int, section: str, block_type: str) -> None:
        nonlocal chunk_idx
        clean = text.strip()
        if len(clean) < 30:
            return
        chunk_idx += 1
        cid_hash = hashlib.sha256(f"{document_id}:{page_num}:{chunk_idx}:{clean[:120]}".encode("utf-8")).hexdigest()[:12]
        chunk_id = f"{document_id}_p{page_num}_c{chunk_idx}_{cid_hash}"
        meta = {
            "chunk_id": chunk_id,
            "document_id": document_id,
            "document_title": str(title or "")[:200],
            "organization": str(base_metadata.get("organization") or "")[:160],
            "source_url": str(base_metadata.get("source_url") or "")[:400],
            "page_number": int(page_num),
            "section": str(section or "General")[:140],
            "block_type": block_type,
            "category": str(base_metadata.get("category") or "government"),
            "hospital_name": str(base_metadata.get("hospital_name") or ""),
            "city": str(base_metadata.get("city") or "National"),
            "state": str(base_metadata.get("state") or "ALL"),
            "language": str(base_metadata.get("language") or "en"),
            "publication_date": str(base_metadata.get("publication_date") or ""),
            "download_date": str(base_metadata.get("downloaded_at") or base_metadata.get("download_date") or ""),
            "document_hash": str(base_metadata.get("sha256") or ""),
            "quality_score": float(base_metadata.get("quality_score") or 0.0),
            "license_status": str(base_metadata.get("license_status") or "unknown"),
            "verification_status": str(base_metadata.get("verification_status") or "validated_source"),
            "authority_score": float(base_metadata.get("authority_score") or 0.85),
        }
        chunks.append(
            ChunkRecord(
                chunk_id=chunk_id,
                document_id=document_id,
                text=clean,
                token_estimate=approx_tokens(clean),
                metadata=meta,
            )
        )

    for p in pages:
        page_num = int(p.get("page_number") or 1)
        page_text = str(p.get("text") or "")
        if not page_text.strip():
            continue
        if base_metadata.get("one_record_per_page") and len(page_text) <= target_chars:
            _emit(page_text, page_num, "Hospital directory record", "prose")
            continue
        blocks = _split_blocks(page_text)
        current_text = ""
        current_section = blocks[0][0] if blocks else "General"
        current_type = "prose"

        for section, btype, btext in blocks:
            # Keep tables isolated and repeat table header if splitting oversized table
            if btype == "table":
                if current_text:
                    _emit(current_text, page_num, current_section, current_type)
                    current_text = ""
                if len(btext) <= max_chars:
                    _emit(f"[{section}]\n{btext}", page_num, section, "table")
                else:
                    rows = btext.splitlines()
                    header = rows[0] if rows else ""
                    acc = [header]
                    acc_len = len(header)
                    for row in rows[1:]:
                        if acc_len + len(row) + 1 > max_chars and len(acc) > 1:
                            _emit(f"[{section}]\n" + "\n".join(acc), page_num, section, "table")
                            acc = [header, row]
                            acc_len = len(header) + len(row) + 1
                        else:
                            acc.append(row)
                            acc_len += len(row) + 1
                    if len(acc) > 1:
                        _emit(f"[{section}]\n" + "\n".join(acc), page_num, section, "table")
                continue

            # Prose blocks: combine up to target_chars within section, add overlap on split
            if section != current_section and current_text:
                _emit(current_text, page_num, current_section, current_type)
                current_text = ""
                current_section = section
                current_type = "prose"

            if not current_text:
                current_section = section
                current_text = f"[{section}]\n{btext}" if section != "General" else btext
                if len(current_text) > max_chars:
                    # Hard sentence/char split with overlap
                    start = 0
                    while start < len(btext):
                        end = min(len(btext), start + target_chars)
                        if end < len(btext):
                            sp = btext.rfind(" ", start, end)
                            if sp > start + target_chars // 2:
                                end = sp
                        prefix = f"[{section}]\n" if section != "General" else ""
                        _emit(prefix + btext[start:end], page_num, section, "prose")
                        if end >= len(btext):
                            break
                        start = max(start + 1, end - overlap_chars)
                    current_text = ""
            elif len(current_text) + len(btext) + 2 <= target_chars:
                current_text = f"{current_text}\n\n{btext}"
            else:
                _emit(current_text, page_num, current_section, current_type)
                tail = current_text[-overlap_chars:].strip()
                prefix = f"[{section}]\n" if section != "General" else ""
                current_text = f"{prefix}{tail}\n\n{btext}" if tail else f"{prefix}{btext}"

        if current_text:
            _emit(current_text, page_num, current_section, current_type)

    return chunks
