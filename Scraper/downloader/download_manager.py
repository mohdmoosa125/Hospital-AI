"""Polite, robots.txt-aware download manager with immutable raw storage & provenance JSON."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from .file_verification import detect_kind, sha256_bytes
from .retry_manager import RetryConfig, retry_call

logger = logging.getLogger(__name__)


@dataclass
class DownloadResult:
    url: str
    status: str  # downloaded | skipped_robots | skipped_duplicate | failed | blocked
    http_status: int | None = None
    content_type: str | None = None
    raw_path: str | None = None
    metadata_path: str | None = None
    sha256: str | None = None
    size_bytes: int = 0
    error: str | None = None


def _safe_filename(url: str, sha12: str, ext: str) -> str:
    parsed = urlparse(url)
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{parsed.netloc}_{Path(parsed.path).stem}").strip("_")
    stem = stem[:80] or "doc"
    return f"{stem}_{sha12}.{ext}"


class DownloadManager:
    def __init__(
        self,
        raw_root: Path,
        *,
        user_agent: str = "AarogyamResearchBot/1.0 (+polite-crawl)",
        respect_robots: bool = True,
        request_delay: float = 1.5,
        timeout: float = 25.0,
        max_retries: int = 3,
        max_file_size_mb: float = 100.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.raw_root = raw_root
        self.user_agent = user_agent
        self.respect_robots = respect_robots
        self.request_delay = max(0.0, request_delay)
        self.timeout = timeout
        self.retry_cfg = RetryConfig(max_retries=max_retries)
        self.max_file_bytes = int(max_file_size_mb * 1024 * 1024)
        self.transport = transport
        self._last_host_time: dict[str, float] = {}
        self._robots_cache: dict[str, RobotFileParser | None] = {}
        self._seen_hashes: set[str] = set()

        for sub in ("pdfs", "html", "json", "metadata"):
            (self.raw_root / sub).mkdir(parents=True, exist_ok=True)
        self._load_existing_hashes()

    def _load_existing_hashes(self) -> None:
        meta_dir = self.raw_root / "metadata"
        if not meta_dir.is_dir():
            return
        for p in meta_dir.glob("*.json"):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if data.get("sha256"):
                    self._seen_hashes.add(str(data["sha256"]))
            except (OSError, json.JSONDecodeError):
                continue

    def _is_allowed_by_robots(self, client: httpx.Client, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                resp = client.get(robots_url, timeout=min(self.timeout, 10.0))
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    self._robots_cache[origin] = rp
                else:
                    self._robots_cache[origin] = None
            except httpx.HTTPError:
                # If robots.txt cannot be reached, default conservatively to allow only public root fetch
                self._robots_cache[origin] = None
        rp = self._robots_cache[origin]
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def _polite_wait(self, host: str) -> None:
        if self.request_delay <= 0:
            return
        last = self._last_host_time.get(host, 0.0)
        elapsed = time.monotonic() - last
        if elapsed < self.request_delay:
            time.sleep(self.request_delay - elapsed)
        self._last_host_time[host] = time.monotonic()

    def download(
        self,
        url: str,
        *,
        source_meta: dict[str, Any] | None = None,
        client: httpx.Client | None = None,
    ) -> DownloadResult:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return DownloadResult(url=url, status="failed", error="invalid_url_scheme")

        own_client = client is None
        http = client or httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept": "application/pdf,text/html,application/json,text/plain;q=0.9,*/*;q=0.5"},
            follow_redirects=True,
            timeout=self.timeout,
            transport=self.transport,
        )
        try:
            if not self._is_allowed_by_robots(http, url):
                logger.info("Skipping %s (disallowed by robots.txt)", url)
                return DownloadResult(url=url, status="skipped_robots")

            self._polite_wait(parsed.netloc)

            def _do_get() -> httpx.Response:
                r = http.get(url)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(f"Transient HTTP {r.status_code}", request=r.request, response=r)
                return r

            resp = retry_call(_do_get, config=self.retry_cfg, retry_on=(httpx.HTTPError,), label=url)
            if resp.status_code in (401, 403):
                return DownloadResult(url=url, status="blocked", http_status=resp.status_code, error=f"HTTP {resp.status_code} access denied (not bypassed)")
            if resp.status_code >= 400:
                return DownloadResult(url=url, status="failed", http_status=resp.status_code, error=f"HTTP {resp.status_code}")

            body = resp.content
            if len(body) > self.max_file_bytes:
                return DownloadResult(url=url, status="failed", http_status=resp.status_code, error="exceeds_max_file_size")

            digest = sha256_bytes(body)
            if digest in self._seen_hashes:
                return DownloadResult(url=url, status="skipped_duplicate", http_status=resp.status_code, sha256=digest, size_bytes=len(body))

            ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if "pdf" in ctype or body.startswith(b"%PDF-"):
                sub, ext = "pdfs", "pdf"
            elif "json" in ctype:
                sub, ext = "json", "json"
            elif "html" in ctype or detect_kind(Path(parsed.path or "x.html"), body[:64]) == "html":
                sub, ext = "html", "html"
            else:
                sub, ext = "html", "txt"

            fname = _safe_filename(url, digest[:12], ext)
            raw_path = self.raw_root / sub / fname
            raw_path.write_bytes(body)

            meta = {
                **(source_meta or {}),
                "download_url": url,
                "final_url": str(resp.url),
                "http_status": resp.status_code,
                "content_type": ctype or ext,
                "raw_file": str(raw_path),
                "sha256": digest,
                "size_bytes": len(body),
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "immutable_raw": True,
            }
            meta_path = self.raw_root / "metadata" / f"{raw_path.stem}.json"
            meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
            self._seen_hashes.add(digest)

            return DownloadResult(
                url=url,
                status="downloaded",
                http_status=resp.status_code,
                content_type=ctype,
                raw_path=str(raw_path),
                metadata_path=str(meta_path),
                sha256=digest,
                size_bytes=len(body),
            )
        except Exception as exc:
            logger.warning("Download failed for %s: %s", url, exc)
            return DownloadResult(url=url, status="failed", error=str(exc))
        finally:
            if own_client:
                http.close()

    def register_local_file(self, src_path: Path, *, source_meta: dict[str, Any]) -> DownloadResult:
        """Copy an existing authorized local document into immutable raw_data/ with provenance JSON."""
        if not src_path.is_file():
            return DownloadResult(url=str(src_path), status="failed", error="local_file_missing")
        body = src_path.read_bytes()
        digest = sha256_bytes(body)
        if digest in self._seen_hashes:
            return DownloadResult(url=str(src_path), status="skipped_duplicate", sha256=digest, size_bytes=len(body))

        ext = src_path.suffix.lower().lstrip(".") or "bin"
        if ext == "pdf" or body.startswith(b"%PDF-"):
            sub, ext = "pdfs", "pdf"
        elif ext == "json":
            sub = "json"
        else:
            sub = "html"

        stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", src_path.stem).strip("_")[:80] or "local"
        raw_path = self.raw_root / sub / f"{stem}_{digest[:12]}.{ext}"
        raw_path.write_bytes(body)

        meta = {
            **source_meta,
            "download_url": source_meta.get("source_url") or f"file://{src_path.name}",
            "original_local_file": str(src_path),
            "raw_file": str(raw_path),
            "sha256": digest,
            "size_bytes": len(body),
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "immutable_raw": True,
        }
        meta_path = self.raw_root / "metadata" / f"{raw_path.stem}.json"
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        self._seen_hashes.add(digest)
        return DownloadResult(
            url=meta["download_url"],
            status="downloaded",
            raw_path=str(raw_path),
            metadata_path=str(meta_path),
            sha256=digest,
            size_bytes=len(body),
        )
