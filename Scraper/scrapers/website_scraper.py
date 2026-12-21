"""HTML page scraper & clean visible text extractor (zero heavy browser deps)."""

from __future__ import annotations

import html
import re
from pathlib import Path

from Scraper.downloader.download_manager import DownloadManager, DownloadResult
from Scraper.sources.base import SourceSpec

from .pdf_scraper import discover_pdf_links

SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript|svg|header|footer|nav)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
BLOCK_BREAK_RE = re.compile(r"</?(?:p|div|br|li|tr|h[1-6]|section|article|table|thead|tbody)\b[^>]*>", re.IGNORECASE)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def extract_title_from_html(html_text: str) -> str:
    m = TITLE_RE.search(html_text or "")
    if not m:
        return ""
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub("", m.group(1)))).strip()[:200]


def extract_visible_text_from_html(html_text: str) -> str:
    cleaned = SCRIPT_STYLE_RE.sub("\n", html_text or "")
    cleaned = BLOCK_BREAK_RE.sub("\n", cleaned)
    cleaned = TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def scrape_source_pages(
    dm: DownloadManager,
    source: SourceSpec,
    *,
    follow_pdfs: bool = True,
    max_pdfs_per_page: int = 5,
) -> list[DownloadResult]:
    results: list[DownloadResult] = []
    meta = source.to_metadata()
    for url in source.seed_urls:
        res = dm.download(url, source_meta=meta)
        results.append(res)
        if follow_pdfs and res.status == "downloaded" and res.raw_path and res.raw_path.endswith(".html"):
            try:
                html_text = Path(res.raw_path).read_text(encoding="utf-8", errors="ignore")
                pdf_links = discover_pdf_links(html_text, url, same_domain_only=True)
                for pdf_url in pdf_links[:max_pdfs_per_page]:
                    results.append(dm.download(pdf_url, source_meta=meta))
            except OSError:
                continue
    return results
