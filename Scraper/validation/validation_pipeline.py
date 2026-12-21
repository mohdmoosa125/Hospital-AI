"""Strict Raw -> Validated -> Approved/Quarantined/Rejected pipeline."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from Scraper.cleaning import clean_text, detect_script_language, extract_entities, readable_char_ratio
from Scraper.downloader.file_verification import verify_file_integrity
from Scraper.scrapers.website_scraper import extract_title_from_html, extract_visible_text_from_html

from .duplicate_detector import DuplicateDetector
from .pdf_validator import validate_and_extract_pdf
from .quality_scorer import compute_quality_score
from .source_validator import validate_source_metadata


CATEGORY_DIR_MAP = {
    "hospitals": "hospitals",
    "services": "hospitals",
    "pricing": "hospitals",
    "government": "government",
    "medical_guidelines": "medical_guidelines",
    "diagnostics": "diagnostics",
    "insurance": "insurance",
}


class ValidationPipeline:
    def __init__(
        self,
        *,
        raw_root: Path,
        final_root: Path,
        rejected_root: Path,
        quarantine_root: Path,
        reports_root: Path,
        approve_threshold: float = 65.0,
        quarantine_threshold: float = 40.0,
        enable_ocr: bool = True,
        ocr_lang: str = "eng+hin",
    ) -> None:
        self.raw_root = raw_root
        self.final_root = final_root
        self.rejected_root = rejected_root
        self.quarantine_root = quarantine_root
        self.reports_root = reports_root
        self.approve_threshold = approve_threshold
        self.quarantine_threshold = quarantine_threshold
        self.enable_ocr = enable_ocr
        self.ocr_lang = ocr_lang
        self.dedup = DuplicateDetector()

        for d in (
            self.final_root / "hospitals",
            self.final_root / "government",
            self.final_root / "medical_guidelines",
            self.final_root / "diagnostics",
            self.final_root / "insurance",
            self.final_root / "extracted_text",
            self.final_root / "tables",
            self.final_root / "metadata",
            self.rejected_root,
            self.quarantine_root,
            self.reports_root,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def _load_meta_for(self, raw_file: Path) -> dict[str, Any]:
        meta_path = self.raw_root / "metadata" / f"{raw_file.stem}.json"
        if meta_path.is_file():
            try:
                return json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def process_file(self, raw_file: Path) -> dict[str, Any]:
        meta = self._load_meta_for(raw_file)
        integ = verify_file_integrity(raw_file)
        if not integ["valid"]:
            return self._route_rejected(raw_file, meta, reason=integ["reason"], size_bytes=integ["size_bytes"])

        sha = integ["sha256"]
        size_bytes = integ["size_bytes"]
        kind = integ["kind"]
        doc_id = f"doc_{sha[:16]}"

        src_val = validate_source_metadata(meta)
        if not src_val["valid"]:
            return self._route_rejected(
                raw_file, meta, reason=f"source_invalid:{','.join(src_val['errors'])}", size_bytes=size_bytes, sha256=sha
            )

        # Extract text by file kind
        pages: list[dict[str, Any]] = []
        full_text = ""
        title = str(meta.get("source_name") or raw_file.stem)
        ocr_required = False
        ocr_processed = False
        readable = 0.0

        if kind == "pdf":
            pdf_res = validate_and_extract_pdf(
                raw_file,
                enable_ocr=self.enable_ocr,
                ocr_lang=self.ocr_lang,
            )
            if not pdf_res["valid"]:
                return self._route_rejected(raw_file, meta, reason=pdf_res["reason"], size_bytes=size_bytes, sha256=sha)
            pages = pdf_res["pages"]
            full_text = pdf_res["full_text"]
            readable = pdf_res["readable_ratio"]
            ocr_required = pdf_res["ocr_required"]
            ocr_processed = pdf_res["ocr_processed_pages"] > 0
        elif kind == "html":
            raw_html = raw_file.read_text(encoding="utf-8", errors="ignore")
            extracted_title = extract_title_from_html(raw_html)
            if extracted_title:
                title = extracted_title
            full_text = clean_text(extract_visible_text_from_html(raw_html))
            readable = readable_char_ratio(full_text)
            pages = [{"page_number": 1, "text": full_text, "char_count": len(full_text), "readable_ratio": round(readable, 3), "extraction_method": "html_strip"}]
        elif kind == "json":
            raw_json_text = raw_file.read_text(encoding="utf-8", errors="ignore")
            try:
                parsed = json.loads(raw_json_text)
                full_text = clean_text(json.dumps(parsed, ensure_ascii=False, indent=2))
            except json.JSONDecodeError:
                return self._route_rejected(raw_file, meta, reason="invalid_json", size_bytes=size_bytes, sha256=sha)
            readable = readable_char_ratio(full_text)
            pages = [{"page_number": 1, "text": full_text, "char_count": len(full_text), "readable_ratio": round(readable, 3), "extraction_method": "json_parse"}]
        else:
            full_text = clean_text(raw_file.read_text(encoding="utf-8", errors="ignore"))
            readable = readable_char_ratio(full_text)
            pages = [{"page_number": 1, "text": full_text, "char_count": len(full_text), "readable_ratio": round(readable, 3), "extraction_method": "plain_text"}]

        is_dup, dup_kind, dup_of = self.dedup.check_and_register(doc_id, sha, full_text)
        if is_dup:
            return self._route_rejected(
                raw_file, meta, reason=f"duplicate:{dup_kind}:{dup_of}", size_bytes=size_bytes, sha256=sha, is_duplicate=True
            )

        qres = compute_quality_score(
            text=full_text,
            page_count=len(pages),
            readable_ratio=readable,
            source_authority=src_val["authority_score"],
            metadata_completeness=src_val["metadata_completeness"],
            ocr_required=ocr_required,
            ocr_processed=ocr_processed,
            approve_threshold=self.approve_threshold,
            quarantine_threshold=self.quarantine_threshold,
        )

        lang = str(meta.get("language") or detect_script_language(full_text))
        if lang == "en" and full_text:
            detected = detect_script_language(full_text)
            if detected != "en":
                lang = detected

        entities = extract_entities(full_text)
        cat = str(meta.get("category") or "government")
        subdir = CATEGORY_DIR_MAP.get(cat, "government")

        record = {
            "document_id": doc_id,
            "title": title,
            "category": cat,
            "organization": meta.get("organization", ""),
            "source_url": meta.get("source_url") or meta.get("download_url", ""),
            "state": meta.get("state", "ALL"),
            "city": meta.get("city", "National"),
            "language": lang,
            "license_status": meta.get("license_status", "unknown"),
            "publication_date": meta.get("publication_date", ""),
            "downloaded_at": meta.get("downloaded_at", ""),
            "validated_at": datetime.now(timezone.utc).isoformat(),
            "sha256": sha,
            "size_bytes": size_bytes,
            "file_kind": kind,
            "page_count": len(pages),
            "total_chars": len(full_text),
            "ocr_required": ocr_required,
            "ocr_processed": ocr_processed,
            "quality_score": qres["score"],
            "quality_breakdown": qres["breakdown"],
            "decision": qres["decision"],
            "raw_file": str(raw_file),
            "entities": entities,
        }

        if qres["decision"] == "approved":
            final_doc_path = self.final_root / subdir / raw_file.name
            shutil.copy2(raw_file, final_doc_path)
            extracted_path = self.final_root / "extracted_text" / f"{doc_id}.json"
            extracted_path.write_text(
                json.dumps({"document_id": doc_id, "title": title, "pages": pages, "full_text": full_text}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            record["final_file"] = str(final_doc_path)
            record["extracted_text_file"] = str(extracted_path)
            meta_out = self.final_root / "metadata" / f"{doc_id}.json"
            meta_out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            return record

        if qres["decision"] == "quarantine":
            q_file = self.quarantine_root / raw_file.name
            shutil.copy2(raw_file, q_file)
            record["quarantine_file"] = str(q_file)
            record["reason"] = "ocr_pending" if (ocr_required and not ocr_processed) else "below_approve_threshold"
            (self.quarantine_root / f"{doc_id}.meta.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return record

        return self._route_rejected(
            raw_file, meta, reason="below_quarantine_threshold", size_bytes=size_bytes, sha256=sha, score=qres["score"]
        )

    def _route_rejected(
        self,
        raw_file: Path,
        meta: dict[str, Any],
        *,
        reason: str,
        size_bytes: int = 0,
        sha256: str = "",
        score: float = 0.0,
        is_duplicate: bool = False,
    ) -> dict[str, Any]:
        dest = self.rejected_root / raw_file.name
        if raw_file.is_file() and not dest.exists():
            shutil.copy2(raw_file, dest)
        record = {
            "document_id": f"rej_{sha256[:12]}" if sha256 else f"rej_{raw_file.stem}",
            "raw_file": str(raw_file),
            "rejected_file": str(dest),
            "source_url": meta.get("source_url") or meta.get("download_url", ""),
            "category": meta.get("category", "unknown"),
            "sha256": sha256,
            "size_bytes": size_bytes,
            "quality_score": score,
            "decision": "rejected",
            "reason": reason,
            "is_duplicate": is_duplicate,
            "validated_at": datetime.now(timezone.utc).isoformat(),
        }
        (self.rejected_root / f"{raw_file.stem}.rejected.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return record

    def run_all(self) -> dict[str, Any]:
        files: list[Path] = []
        for sub in ("pdfs", "html", "json"):
            d = self.raw_root / sub
            if d.is_dir():
                files.extend(sorted(p for p in d.iterdir() if p.is_file()))

        results = [self.process_file(f) for f in files]
        approved = [r for r in results if r["decision"] == "approved"]
        quarantined = [r for r in results if r["decision"] == "quarantine"]
        rejected = [r for r in results if r["decision"] == "rejected"]
        duplicates = sum(1 for r in rejected if r.get("is_duplicate"))
        ocr_needed = sum(1 for r in results if r.get("ocr_required"))
        total_bytes = sum(r.get("size_bytes", 0) for r in results)
        avg_score = round(sum(r.get("quality_score", 0.0) for r in results) / max(1, len(results)), 2)

        by_source: dict[str, dict[str, int]] = {}
        for r in results:
            cat = r.get("category", "unknown")
            by_source.setdefault(cat, {"approved": 0, "quarantine": 0, "rejected": 0})
            by_source[cat][r["decision"]] += 1

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_processed": len(results),
            "approved_count": len(approved),
            "quarantined_count": len(quarantined),
            "rejected_count": len(rejected),
            "duplicate_count": duplicates,
            "ocr_required_count": ocr_needed,
            "average_quality_score": avg_score,
            "storage_consumed_bytes": total_bytes,
            "storage_consumed_mb": round(total_bytes / (1024 * 1024), 3),
            "category_breakdown": by_source,
            "failures": [
                {"file": r["raw_file"], "decision": r["decision"], "reason": r.get("reason", "")}
                for r in results
                if r["decision"] != "approved"
            ],
        }
        report_path = self.reports_root / "validation_report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
