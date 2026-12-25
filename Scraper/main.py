"""CLI entry point for the separate Healthcare Scraper & Validation Pipeline.

Examples:
    python -m Scraper.main --mode list-sources
    python -m Scraper.main --mode crawl --category diagnostics --max-per-source 2
    python -m Scraper.main --mode ingest-local --file data/rag/pdfs/delhi-panel.pdf --category government --org "CGHS / Public Panel" --url "https://cghs.nic.in/"
    python -m Scraper.main --mode validate
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from Scraper.downloader import DownloadManager
from Scraper.scrapers import scrape_source_pages
from Scraper.sources import load_all_sources, load_scraper_config
from Scraper.validation import ValidationPipeline


def _setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "scraper.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def build_pipeline(cfg: dict) -> ValidationPipeline:
    paths = cfg.get("paths") or {}
    val = cfg.get("validation") or {}
    return ValidationPipeline(
        raw_root=BASE_DIR / paths.get("raw_data", "Scraper/raw_data"),
        final_root=BASE_DIR / paths.get("final_data", "data/final"),
        rejected_root=BASE_DIR / paths.get("rejected", "Scraper/rejected"),
        quarantine_root=BASE_DIR / paths.get("quarantine", "Scraper/quarantine"),
        reports_root=BASE_DIR / paths.get("reports", "Scraper/reports"),
        approve_threshold=float(val.get("approve_threshold", 65.0)),
        quarantine_threshold=float(val.get("quarantine_threshold", 40.0)),
        near_dup_threshold=float(val.get("duplicate_similarity_threshold", 0.90)),
        enable_ocr=bool(val.get("enable_ocr_fallback", True)),
        ocr_lang=str(val.get("ocr_languages", "eng+hin")),
    )


def _use_os_trust_store() -> None:
    """Verify TLS against the OS certificate store (corporate/AV interception roots). Never disables verification."""
    try:
        import truststore  # optional dependency

        truststore.inject_into_ssl()
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    _use_os_trust_store()
    parser = argparse.ArgumentParser(description="Aarogyam Healthcare Scraper & Validation Pipeline")
    parser.add_argument("--mode", choices=["list-sources", "crawl", "ingest-local", "validate", "validate-incremental", "all"], required=True)
    parser.add_argument("--category", default=None, help="Filter sources by category")
    parser.add_argument("--max-sources", type=int, default=5, help="Max sources to crawl per run")
    parser.add_argument("--max-pdfs-per-page", type=int, default=3, help="Max linked PDFs per crawled page")
    parser.add_argument("--file", default=None, help="Local authorized file for ingest-local")
    parser.add_argument("--org", default="Authorized Public Source", help="Organization name for ingest-local")
    parser.add_argument("--url", default="https://example.org/local-authorized", help="Provenance URL for ingest-local")
    parser.add_argument("--license", default="official_public_reference", help="License status for ingest-local")
    args = parser.parse_args(argv)

    cfg = load_scraper_config()
    sc_cfg = cfg.get("scraper") or {}
    paths = cfg.get("paths") or {}
    _setup_logging(BASE_DIR / paths.get("logs", "Scraper/logs"))

    if args.mode == "list-sources":
        sources = load_all_sources(category=args.category)
        for s in sources:
            print(f"- [{s.category}] {s.id}: {s.name} ({s.url}) | license={s.license_status}")
        print(f"Total enabled sources: {len(sources)}")
        return 0

    dm = DownloadManager(
        BASE_DIR / paths.get("raw_data", "Scraper/raw_data"),
        user_agent=str(sc_cfg.get("user_agent", "AarogyamResearchBot/1.0")),
        respect_robots=bool(sc_cfg.get("respect_robots_txt", True)),
        request_delay=float(sc_cfg.get("request_delay_seconds", 1.5)),
        timeout=float(sc_cfg.get("timeout_seconds", 25)),
        max_retries=int(sc_cfg.get("max_retries", 3)),
        max_file_size_mb=float(sc_cfg.get("max_file_size_mb", 100)),
    )

    if args.mode == "ingest-local":
        if not args.file:
            print("ERROR: --file is required for --mode ingest-local", file=sys.stderr)
            return 2
        res = dm.register_local_file(
            Path(args.file),
            source_meta={
                "source_id": f"local-{Path(args.file).stem}",
                "source_name": Path(args.file).stem,
                "organization": args.org,
                "category": args.category or "government",
                "source_url": args.url,
                "license_status": args.license,
                "authority_score": 0.90,
                "language": "en",
            },
        )
        print(json.dumps(res.__dict__, indent=2))
        return 0 if res.status in ("downloaded", "skipped_duplicate") else 1

    if args.mode in ("crawl", "all"):
        sources = load_all_sources(category=args.category)[: args.max_sources]
        summary = {"crawled_sources": len(sources), "downloaded": 0, "skipped_robots": 0, "skipped_duplicate": 0, "blocked": 0, "failed": 0, "results": []}
        for src in sources:
            for r in scrape_source_pages(dm, src, follow_pdfs=True, max_pdfs_per_page=args.max_pdfs_per_page):
                summary[r.status] = summary.get(r.status, 0) + 1
                summary["results"].append({"source": src.id, "url": r.url, "status": r.status, "size_bytes": r.size_bytes, "error": r.error})
        rep_dir = BASE_DIR / paths.get("reports", "Scraper/reports")
        rep_dir.mkdir(parents=True, exist_ok=True)
        (rep_dir / "crawl_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))

    if args.mode == "validate-incremental":
        report = build_pipeline(cfg).run_incremental()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    if args.mode in ("validate", "all"):
        pipeline = build_pipeline(cfg)
        report = pipeline.run_all()
        print(json.dumps(report, indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
