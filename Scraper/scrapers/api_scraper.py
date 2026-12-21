"""Structured JSON API scraper using DownloadManager provenance."""

from __future__ import annotations

from typing import Any

from Scraper.downloader.download_manager import DownloadManager, DownloadResult


def fetch_json_api(
    dm: DownloadManager,
    endpoint_url: str,
    *,
    source_meta: dict[str, Any],
) -> DownloadResult:
    return dm.download(endpoint_url, source_meta=source_meta)
