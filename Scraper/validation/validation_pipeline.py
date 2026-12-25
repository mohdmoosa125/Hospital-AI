"""Strict Raw -> Validated -> Approved/Quarantined/Rejected pipeline."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from Scraper.cleaning import clean_text, detect_script_language, extract_entities, readable_char_ratio
from Scraper.downloader.file_verification import verify_file_integrity
from Scraper.scrapers.website_scraper import extract_title_from_html, extract_visible_text_from_html

from .duplicate_detector import DuplicateDetector, LedgerDuplicateIndex, normalized_text_hash
from .pdf_validator import validate_and_extract_pdf
from .quality_scorer import compute_quality_score
from .source_validator import validate_source_metadata


# Healthcare relevance lexicon for the irrelevant-content filter (EN + HI)
HEALTH_LEXICON = (
    "hospital", "doctor", "patient", "disease", "symptom", "treatment", "health", "medical", "clinic", "surgery",
    "diagnos", "medicine", "blood", "pain", "infection", "nurse", "therapy", "scan", "cancer", "heart", "diabetes",
    "ward", "emergency", "icu", "opd", "vaccin", "pregnan", "injury", "fever", "kidney", "liver", "lung", "bone",
    "physician", "specialist", "department", "pharmacy", "laboratory", "pathology", "radiology", "mri", "x-ray",
    "ayushman", "pm-jay", "insurance", "hospitali", "outpatient", "inpatient", "dialysis", "orthop", "cardio",
    "neuro", "paediat", "pediat", "gynae", "ophthal", "dental", "maternal", "immuni", "tuberculosis", "malaria",
    "अस्पताल", "स्वास्थ्य", "चिकित्सा", "रोग", "उपचार", "डॉक्टर", "मरीज", "दवा",
)


def healthcare_relevance(text: str) -> dict[str, Any]:
    low = (text or "").lower()
    hits = {t for t in HEALTH_LEXICON if t in low}
    words = max(1, len(low.split()))
    occurrences = sum(low.count(t) for t in hits)
    return {"distinct_terms": len(hits), "per_1000_words": round(occurrences * 1000 / words, 2), "terms": sorted(hits)[:12]}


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
        min_text_chars: int = 200,
        min_health_terms: int = 4,
        near_dup_threshold: float = 0.90,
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
        self.min_text_chars = min_text_chars
        self.min_health_terms = min_health_terms
        # Incremental mode: persistent duplicate index + ledger of already-validated raw files
        self.dup_index: LedgerDuplicateIndex | None = None
        self.near_dup_threshold = near_dup_threshold
        self.ledger_path = self.reports_root / "validation_ledger.json"
        self.rejected_log_path = self.reports_root / "rejected_records.jsonl"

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

        text_hash = normalized_text_hash(full_text)
        src_url = str(meta.get("download_url") or meta.get("final_url") or meta.get("source_url") or "")
        near_dup_of: str | None = None
        if self.dup_index is not None:
            # MVP strict stages: empty -> irrelevant -> duplicate (sha / url / text) -> near-duplicate (review)
            scanned_pdf = kind == "pdf" and ocr_required
            if len(full_text.strip()) < self.min_text_chars and not scanned_pdf:
                return self._route_rejected(raw_file, meta, reason="empty_or_too_short_content", size_bytes=size_bytes, sha256=sha)
            rel = healthcare_relevance(full_text)
            low = full_text.lower()
            # Official hospital directories (e.g. district NIC lists) are mostly facility names
            directory_page = str(meta.get("category")) in ("hospitals", "government", "services") and (
                low.count("hospital") + low.count("health centre") + low.count("chc") + low.count("phc") + low.count("अस्पताल")) >= 3
            if rel["distinct_terms"] < self.min_health_terms and not directory_page and not scanned_pdf:
                return self._route_rejected(raw_file, meta, reason=f"irrelevant_non_healthcare:{rel['distinct_terms']}_terms", size_bytes=size_bytes, sha256=sha)
            # Recruitment / exam-result notices on hospital sites are not healthcare information.
            if re.search(r"recruitment|vacanc|/career/|walk-in interview|result notification|selection list", src_url + " " + low[:3000]) \
                    and not re.search(r"rate list|charges|tariff|package rate", low[:3000]):
                return self._route_rejected(raw_file, meta, reason="irrelevant_non_healthcare:recruitment_notice", size_bytes=size_bytes, sha256=sha)
            dup_kind, dup_of = self.dup_index.check(sha256=sha, url=src_url, text_hash=text_hash, text=full_text)
            if dup_kind and dup_kind != "near_duplicate_text":
                return self._route_rejected(
                    raw_file, meta, reason=f"duplicate:{dup_kind}:{dup_of}", size_bytes=size_bytes, sha256=sha, is_duplicate=True
                )
            if dup_kind == "near_duplicate_text":
                near_dup_of = dup_of
        else:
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

        record["content_hash"] = text_hash
        record["canonical_source"] = src_url
        if near_dup_of and qres["decision"] == "approved":
            # Similar but possibly medically different: hold for human review instead of deleting
            qres["decision"] = "quarantine"
            record["decision"] = "quarantine"
            record["near_duplicate_of"] = near_dup_of
        if self.dup_index is not None and qres["decision"] in ("approved", "quarantine"):
            self.dup_index.register(doc_id, sha256=sha, url=src_url, text_hash=text_hash, text=full_text)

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
            record["reason"] = (
                f"pending_review:near_duplicate_of:{near_dup_of}" if near_dup_of
                else "pending_review:scanned_pdf_no_text_layer" if (ocr_required and not ocr_processed)
                else "pending_review:below_approve_threshold"
            )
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
        try:
            with self.rejected_log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({k: record[k] for k in ("validated_at", "raw_file", "source_url", "reason", "is_duplicate")}, ensure_ascii=False) + "\n")
        except OSError:
            pass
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


    # ------------------------------------------------------------------ incremental (MVP)
    def _load_ledger(self) -> dict[str, Any]:
        if self.ledger_path.is_file():
            try:
                return json.loads(self.ledger_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
        return {"files": {}}

    def run_incremental(self, *, full: bool = False, should_stop=None, progress_cb=None) -> dict[str, Any]:
        """Validate only raw files not seen before. Duplicate index persists via the ledger.

        RAW -> extraction -> cleaning -> irrelevant/empty removal -> duplicate detection ->
        source + metadata validation -> quality check -> approved | pending review | rejected.
        """
        ledger = {"files": {}} if full else self._load_ledger()
        files_state: dict[str, Any] = ledger.setdefault("files", {})
        self.dup_index = LedgerDuplicateIndex(self.near_dup_threshold)
        # Re-register previously accepted documents so new files are checked against them
        for name, rec in files_state.items():
            if rec.get("decision") in ("approved", "quarantine"):
                text = ""
                ext = rec.get("extracted_text_file")
                if ext and Path(ext).is_file():
                    try:
                        text = json.loads(Path(ext).read_text(encoding="utf-8")).get("full_text", "")
                    except (OSError, json.JSONDecodeError):
                        text = ""
                self.dup_index.register(rec.get("document_id", name), sha256=rec.get("sha256", ""),
                                        url=rec.get("canonical_source", ""), text_hash=rec.get("content_hash", ""), text=text)

        raw_files: list[Path] = []
        for sub in ("pdfs", "html", "json"):
            d = self.raw_root / sub
            if d.is_dir():
                raw_files.extend(sorted(p for p in d.iterdir() if p.is_file()))
        pending = [f for f in raw_files if f.name not in files_state]
        processed_now = 0
        for i, f in enumerate(pending):
            if should_stop and should_stop():
                break
            try:
                rec = self.process_file(f)
            except Exception as exc:  # one bad file must not stop the pipeline
                rec = self._route_rejected(f, self._load_meta_for(f), reason=f"processing_error:{type(exc).__name__}")
            keep = {k: rec.get(k) for k in ("document_id", "decision", "reason", "sha256", "size_bytes", "category",
                                           "source_url", "canonical_source", "content_hash", "quality_score",
                                           "extracted_text_file", "is_duplicate", "near_duplicate_of", "title", "validated_at")}
            files_state[f.name] = keep
            processed_now += 1
            if progress_cb:
                progress_cb(i + 1, len(pending), f.name, keep.get("decision"))
        ledger["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
        report = self.summarize_ledger(ledger)
        report["processed_this_run"] = processed_now
        report["pending_files_this_run"] = len(pending)
        (self.reports_root / "validation_report_mvp.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        self.dup_index = None
        return report

    def summarize_ledger(self, ledger: dict[str, Any] | None = None) -> dict[str, Any]:
        ledger = ledger or self._load_ledger()
        recs = list((ledger.get("files") or {}).values())
        approved = [r for r in recs if r.get("decision") == "approved"]
        pending = [r for r in recs if r.get("decision") == "quarantine"]
        rejected = [r for r in recs if r.get("decision") == "rejected"]
        dups = [r for r in rejected if r.get("is_duplicate")]
        reasons: dict[str, int] = {}
        for r in rejected + pending:
            key = str(r.get("reason") or "").split(":")[0] or "unknown"
            if r.get("is_duplicate"):
                key = "duplicate:" + str(r.get("reason") or "").split(":")[1]
            reasons[key] = reasons.get(key, 0) + 1
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_records_collected": len(recs),
            "valid_records": len(approved),
            "duplicate_records": len(dups),
            "rejected_records": len(rejected),
            "rejected_non_duplicate": len(rejected) - len(dups),
            "pending_review": len(pending),
            "storage_bytes_collected": sum(int(r.get("size_bytes") or 0) for r in recs),
            "storage_bytes_valid": sum(int(r.get("size_bytes") or 0) for r in approved),
            "reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
            "ledger_updated_at": ledger.get("updated_at"),
        }
