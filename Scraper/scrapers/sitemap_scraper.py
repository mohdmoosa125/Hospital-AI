"""XML sitemap parser & URL discovery."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from Scraper.downloader.download_manager import DownloadManager


def parse_sitemap_xml(xml_text: str, *, include_keywords: tuple[str, ...] = ()) -> list[str]:
    urls: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return urls
    kws = tuple(k.lower() for k in include_keywords)
    for elem in root.iter():
        if elem.tag.endswith("loc") and elem.text:
            loc = elem.text.strip()
            if urlparse(loc).scheme not in ("http", "https"):
                continue
            if kws and not any(k in loc.lower() for k in kws):
                continue
            urls.append(loc)
    return list(dict.fromkeys(urls))


def fetch_sitemap_urls(
    dm: DownloadManager,
    sitemap_url: str,
    *,
    source_meta: dict,
    include_keywords: tuple[str, ...] = (),
) -> list[str]:
    res = dm.download(sitemap_url, source_meta=source_meta)
    if res.status != "downloaded" or not res.raw_path:
        return []
    from pathlib import Path

    xml_text = Path(res.raw_path).read_text(encoding="utf-8", errors="ignore")
    return parse_sitemap_xml(xml_text, include_keywords=include_keywords)
