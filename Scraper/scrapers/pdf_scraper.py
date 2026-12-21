"""PDF link discovery & polite downloading."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from Scraper.downloader.download_manager import DownloadManager, DownloadResult

PDF_HREF_RE = re.compile(r'href\s*=\s*["\']([^"\']*\.pdf(?:\?[^"\']*)?)["\']', re.IGNORECASE)


def discover_pdf_links(html_text: str, base_url: str, *, same_domain_only: bool = True) -> list[str]:
    base_host = urlparse(base_url).netloc.lower()
    seen: set[str] = set()
    out: list[str] = []
    for match in PDF_HREF_RE.finditer(html_text):
        raw = match.group(1).strip()
        if not raw or raw.startswith(("javascript:", "mailto:")):
            continue
        full = urljoin(base_url, raw)
        parsed = urlparse(full)
        if parsed.scheme not in ("http", "https"):
            continue
        if same_domain_only and parsed.netloc.lower() != base_host:
            continue
        if full not in seen:
            seen.add(full)
            out.append(full)
    return out


def scrape_pdf_urls(
    dm: DownloadManager,
    pdf_urls: list[str],
    *,
    source_meta: dict,
    max_files: int = 20,
) -> list[DownloadResult]:
    results: list[DownloadResult] = []
    for url in pdf_urls[:max_files]:
        results.append(dm.download(url, source_meta=source_meta))
    return results
