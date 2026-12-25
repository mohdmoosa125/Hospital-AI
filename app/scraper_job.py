"""Background scraper job controlled from the super-admin panel.

Wraps the separate Scraper package (Scraper/) with a thread-safe, pausable,
stoppable crawl -> validate -> index workflow. Only configured public
healthcare sources (Scraper/config/sources.yaml) are crawled; robots.txt,
polite per-host delays and retries are honoured by Scraper's DownloadManager.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urldefrag, urljoin, urlparse

logger = logging.getLogger("aarogyam.scraper")

MAX_URL_LIST = 300
MAX_LOG_LINES = 150
MAX_WORKERS = 3

DEFAULT_PARAMS: dict[str, Any] = {
    "categories": None,
    "max_sources": 11,
    "max_pages_per_source": 25,
    "discover_links": True,
    "force": False,
    "run_validation": True,
    "run_index": True,
}

HEALTH_KEYWORDS = (
    "hospital", "health", "disease", "symptom", "treatment", "doctor", "department",
    "condition", "test", "scan", "care", "medical", "medicine", "scheme", "pmjay",
    "fact-sheets", "factsheet", "fact sheet", "topic", "clinic", "diagnos", "therapy",
    "vaccin", "immuni", "cancer", "diabetes", "cardio", "maternal", "child-health",
    "nutrition", "infection", "guideline", "protocol", "ayushman", "insurance",
    "specialit", "specialt", "pathology", "radiology", "laborator",
)

HREF_RE = re.compile(r"<a\b[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
SKIP_EXT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|svg|webp|ico|bmp|tiff?|css|js|mjs|json|xml|rss|zip|rar|7z|gz|mp4|mp3|avi|mov|woff2?|ttf|eot|docx?|xlsx?|pptx?)$",
    re.IGNORECASE,
)
SKIP_PATH_TOKENS = ("login", "logout", "signin", "sign-in", "register", "search", "print", "share",
                    "wp-admin", "account", "cart", "feed", "/tag/", "calendar")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_path(base_dir: Path) -> None:
    p = str(Path(base_dir).resolve())
    if p not in sys.path:
        sys.path.insert(0, p)


def build_validation_pipeline(base_dir: Path):
    """Return a ValidationPipeline configured exactly like Scraper/main.py."""
    _ensure_path(base_dir)
    import Scraper.main as scraper_main  # lazy: heavy imports
    from Scraper.sources import load_scraper_config

    return scraper_main.build_pipeline(load_scraper_config())


_TRUST_LOCK = threading.Lock()
_TRUST_DONE = False


def _use_os_trust_store() -> None:
    """Verify TLS against the OS certificate store when `truststore` is installed.

    Certificate verification stays ON; this only fixes CERTIFICATE_VERIFY_FAILED on
    machines whose antivirus/proxy re-signs HTTPS with a locally trusted root.
    """
    global _TRUST_DONE
    with _TRUST_LOCK:
        if _TRUST_DONE:
            return
        _TRUST_DONE = True
        try:
            import truststore  # optional dependency

            truststore.inject_into_ssl()
        except Exception:  # not installed / unsupported: keep certifi defaults
            pass


def _build_download_manager(base_dir: Path):
    """Same constructor arguments as Scraper/main.py."""
    _ensure_path(base_dir)
    _use_os_trust_store()
    from Scraper.downloader import DownloadManager
    from Scraper.sources import load_scraper_config

    cfg = load_scraper_config()
    sc_cfg = cfg.get("scraper") or {}
    paths = cfg.get("paths") or {}
    return DownloadManager(
        Path(base_dir) / paths.get("raw_data", "Scraper/raw_data"),
        user_agent=str(sc_cfg.get("user_agent", "AarogyamResearchBot/1.0")),
        respect_robots=bool(sc_cfg.get("respect_robots_txt", True)),
        request_delay=float(sc_cfg.get("request_delay_seconds", 1.5)),
        timeout=float(sc_cfg.get("timeout_seconds", 25)),
        max_retries=int(sc_cfg.get("max_retries", 3)),
        max_file_size_mb=float(sc_cfg.get("max_file_size_mb", 100)),
    )


def _raw_metadata_dir(base_dir: Path) -> Path:
    _ensure_path(base_dir)
    from Scraper.sources import load_scraper_config

    paths = load_scraper_config().get("paths") or {}
    return Path(base_dir) / paths.get("raw_data", "Scraper/raw_data") / "metadata"


def _norm_url(url: str) -> str:
    return urldefrag(url.strip())[0]


def discover_health_links(html_text: str, base_url: str) -> list[str]:
    """Same-domain http(s) links whose path or anchor text looks healthcare related."""
    base_host = urlparse(base_url).netloc.lower()
    seen: set[str] = set()
    out: list[str] = []
    for m in HREF_RE.finditer(html_text):
        raw = m.group(1).strip()
        if not raw or raw.startswith(("#", "mailto:", "javascript:", "tel:", "data:")):
            continue
        full = _norm_url(urljoin(base_url, raw))
        parsed = urlparse(full)
        if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != base_host:
            continue
        path_l = (parsed.path or "/").lower()
        if SKIP_EXT_RE.search(path_l) or path_l.endswith(".pdf"):
            continue
        full_l = full.lower()
        if any(tok in full_l for tok in SKIP_PATH_TOKENS):
            continue
        anchor = TAG_RE.sub(" ", m.group(2) or "").lower()
        hay = path_l + " " + (parsed.query or "").lower() + " " + anchor
        if not any(k in hay for k in HEALTH_KEYWORDS):
            continue
        if full == _norm_url(base_url) or full in seen:
            continue
        seen.add(full)
        out.append(full)
    return out


class _StopRequested(Exception):
    pass


class ScraperJob:
    def __init__(self, base_dir: Path, on_index: Callable[[], dict] | None = None):
        self.base_dir = Path(base_dir)
        self.on_index = on_index
        self._lock = threading.RLock()
        self._run_event = threading.Event()  # set = running, clear = paused
        self._run_event.set()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = self._fresh_state(None)
        self._state["status"] = "idle"
        self._state["phase"] = "idle"

    # ------------------------------------------------------------------ state
    @staticmethod
    def _fresh_state(params: dict | None) -> dict[str, Any]:
        return {
            "status": "running",
            "phase": "crawl",
            "started_at": None,
            "finished_at": None,
            "params": params,
            "totals": {"queued": 0, "processed": 0, "ok": 0, "failed": 0, "skipped": 0},
            "bytes_collected": 0,
            "current_url": None,
            "ok_urls": deque(maxlen=MAX_URL_LIST),
            "failed_urls": deque(maxlen=MAX_URL_LIST),
            "skipped_urls": deque(maxlen=MAX_URL_LIST),
            "log": deque(maxlen=MAX_LOG_LINES),
            "validation": None,
            "index": None,
            "error": None,
        }

    def _log(self, msg: str, level: int = logging.INFO) -> None:
        line = f"{datetime.now(timezone.utc).strftime('%H:%M:%S')} {msg}"
        with self._lock:
            self._state["log"].append(line)
        logger.log(level, msg)

    def _set(self, **kw: Any) -> None:
        with self._lock:
            self._state.update(kw)

    def status(self) -> dict[str, Any]:
        with self._lock:
            s = self._state
            return {
                "status": s["status"],
                "phase": s["phase"],
                "started_at": s["started_at"],
                "finished_at": s["finished_at"],
                "params": dict(s["params"]) if s["params"] else s["params"],
                "totals": dict(s["totals"]),
                "bytes_collected": s["bytes_collected"],
                "current_url": s["current_url"],
                "ok_urls": list(s["ok_urls"]),
                "failed_urls": list(s["failed_urls"]),
                "skipped_urls": list(s["skipped_urls"]),
                "log": list(s["log"]),
                "validation": s["validation"],
                "index": s["index"],
                "error": s["error"],
            }

    def is_active(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    # --------------------------------------------------------------- controls
    def _begin(self, params: dict, target: Callable[[], None]) -> dict:
        with self._lock:
            if self.is_active():
                raise RuntimeError(f"Scraper job is already {self._state['status']}")
            self._stop_event.clear()
            self._run_event.set()
            self._state = self._fresh_state(params)
            self._state["started_at"] = _now_iso()
            self._thread = threading.Thread(target=self._wrap(target), name="aarogyam-scraper", daemon=True)
            self._thread.start()
        return self.status()

    def start(self, params: dict | None = None) -> dict:
        p = dict(DEFAULT_PARAMS)
        for k, v in (params or {}).items():
            if k in DEFAULT_PARAMS and v is not None:
                p[k] = v
        cats = p.get("categories")
        if isinstance(cats, str):
            cats = [cats]
        p["categories"] = [str(c) for c in cats] if cats else None
        p["max_sources"] = max(1, int(p["max_sources"]))
        p["max_pages_per_source"] = max(1, int(p["max_pages_per_source"]))
        for b in ("discover_links", "force", "run_validation", "run_index"):
            p[b] = bool(p[b])
        return self._begin(p, lambda: self._run_full(p))

    def start_validation_only(self) -> dict:
        p = {"validation_only": True, "run_validation": True, "run_index": True}
        return self._begin(p, lambda: self._run_post(run_validation=True, run_index=True))

    def pause(self) -> dict:
        with self._lock:
            if self.is_active() and self._state["status"] == "running":
                self._run_event.clear()
                self._state["status"] = "paused"
        self._log("Pause requested")
        return self.status()

    def resume(self) -> dict:
        with self._lock:
            if self.is_active() and self._state["status"] == "paused":
                self._state["status"] = "running"
            self._run_event.set()
        self._log("Resumed")
        return self.status()

    def stop(self) -> dict:
        with self._lock:
            if self.is_active():
                self._stop_event.set()
                self._run_event.set()  # unblock paused workers
                self._state["status"] = "stopping"
        self._log("Stop requested")
        return self.status()

    # ---------------------------------------------------------------- running
    def _wrap(self, target: Callable[[], None]) -> Callable[[], None]:
        def runner() -> None:
            try:
                target()
                with self._lock:
                    if self._stop_event.is_set():
                        self._state["status"] = "stopped"
                    else:
                        self._state["status"] = "completed"
                        self._state["phase"] = "done"
                self._log(f"Job finished: {self._state['status']}")
            except _StopRequested:
                self._set(status="stopped")
                self._log("Job stopped")
            except Exception as exc:  # report, never crash the server
                self._set(status="error", error=f"{type(exc).__name__}: {exc}")
                self._log(f"Job error: {type(exc).__name__}: {exc}", logging.ERROR)
                logger.exception("Scraper job failed")
            finally:
                self._set(current_url=None, finished_at=_now_iso())
        return runner

    def _wait_if_paused(self) -> None:
        while not self._run_event.wait(0.5):
            if self._stop_event.is_set():
                break
        if self._stop_event.is_set():
            raise _StopRequested()

    def _run_full(self, p: dict) -> None:
        self._crawl(p)
        if self._stop_event.is_set():
            return
        self._run_post(run_validation=p["run_validation"], run_index=p["run_index"])

    def _run_post(self, *, run_validation: bool, run_index: bool) -> None:
        if run_validation and not self._stop_event.is_set():
            self._set(phase="validate", current_url=None)
            self._log("Validation started (incremental)")
            pipeline = build_validation_pipeline(self.base_dir)

            def progress(i: int, total: int, name: str, decision: Any) -> None:
                self._set(current_url=name)
                if i == total or i % 10 == 0:
                    self._log(f"Validated {i}/{total}: {name} -> {decision}")

            def should_stop() -> bool:
                if self._stop_event.is_set():
                    return True
                while not self._run_event.wait(0.5):
                    if self._stop_event.is_set():
                        return True
                return False

            report = pipeline.run_incremental(should_stop=should_stop, progress_cb=progress)
            self._set(validation=report, current_url=None)
            self._log(f"Validation done: processed={report.get('processed_this_run')} valid_total={report.get('valid_records')}")
        if run_index and self.on_index and not self._stop_event.is_set():
            self._set(phase="index", current_url=None)
            self._log("RAG indexing started")
            result = self.on_index()
            self._set(index=result)
            self._log("RAG indexing done")

    # ------------------------------------------------------------------ crawl
    def _load_collected(self) -> dict[str, str]:
        """URL -> raw file path for everything already in Scraper/raw_data/metadata."""
        out: dict[str, str] = {}
        mdir = _raw_metadata_dir(self.base_dir)
        if not mdir.is_dir():
            return out
        for f in mdir.glob("*.json"):
            try:
                meta = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            raw = str(meta.get("raw_file") or "")
            for key in ("download_url", "final_url"):
                u = meta.get(key)
                if u:
                    out[_norm_url(str(u))] = raw
        return out

    def _crawl(self, p: dict) -> None:
        _ensure_path(self.base_dir)
        from Scraper.sources import load_all_sources

        cats = p.get("categories")
        if cats:
            sources = [s for c in cats for s in load_all_sources(category=c)]
        else:
            sources = load_all_sources()
        sources = sources[: p["max_sources"]]
        collected = {} if p["force"] else self._load_collected()
        self._log(f"Crawl started: {len(sources)} sources, {len(collected)} URLs already collected")

        # Group sources sharing any host so a host is only fetched by one worker (union-find).
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        src_hosts: list[set[str]] = []
        for s in sources:
            hosts = {urlparse(u).netloc.lower() for u in [s.url, *s.seed_urls] if urlparse(u).netloc}
            hosts = hosts or {s.id}
            src_hosts.append(hosts)
            first = next(iter(hosts))
            for h in hosts:
                parent[find(h)] = find(first)
        groups: dict[str, list] = {}
        for s, hosts in zip(sources, src_hosts):
            groups.setdefault(find(next(iter(hosts))), []).append(s)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="aarogyam-crawl") as ex:
            futures = [ex.submit(self._crawl_group, grp, p, collected) for grp in groups.values()]
            for fut in futures:
                try:
                    fut.result()
                except _StopRequested:
                    pass
        t = self.status()["totals"]
        self._log(f"Crawl finished: processed={t['processed']} ok={t['ok']} failed={t['failed']} skipped={t['skipped']}")

    def _record(self, kind: str, url: str, **extra: Any) -> None:
        entry = {"url": url, **extra, "ts": _now_iso()}
        with self._lock:
            tot = self._state["totals"]
            tot["processed"] += 1
            tot[kind] += 1
            self._state[f"{kind}_urls"].append(entry)
            if kind == "ok":
                self._state["bytes_collected"] += int(extra.get("size_bytes") or 0)

    def _crawl_group(self, group: list, p: dict, collected: dict[str, str]) -> None:
        dm = _build_download_manager(self.base_dir)
        for src in group:
            if self._stop_event.is_set():
                raise _StopRequested()
            self._crawl_source(dm, src, p, collected)

    def _crawl_source(self, dm, src, p: dict, collected: dict[str, str]) -> None:
        from Scraper.scrapers.pdf_scraper import discover_pdf_links

        meta = src.to_metadata()
        cap = p["max_pages_per_source"]
        queue: deque[tuple[str, bool]] = deque()  # (url, is_seed)
        seen: set[str] = set()
        fetch_budget = cap  # network fetches allowed for this source
        seeds = list(src.seed_urls or [src.url])
        considered_limit = len(seeds) + cap * 4  # bound on URLs considered (incl. already-collected skips)

        def enqueue(url: str, is_seed: bool) -> None:
            u = _norm_url(url)
            if u in seen or len(seen) >= considered_limit:
                return
            seen.add(u)
            queue.append((u, is_seed))
            with self._lock:
                self._state["totals"]["queued"] += 1

        for u in seeds:
            enqueue(u, True)
        self._log(f"[{src.id}] {len(queue)} seed URLs")

        while queue:
            self._wait_if_paused()
            url, is_seed = queue.popleft()
            html_path: str | None = None
            if url in collected:
                self._record("skipped", url, reason="already_collected")
                self._log(f"[{src.id}] skipped already_collected {url}")
                raw = collected[url]
                if is_seed and raw.endswith(".html"):
                    html_path = raw
            else:
                if fetch_budget <= 0:
                    with self._lock:  # dropped by the per-source cap: not really queued
                        self._state["totals"]["queued"] -= 1
                    continue
                fetch_budget -= 1
                self._set(current_url=url)
                res = dm.download(url, source_meta=meta)
                if res.status == "downloaded":
                    self._record("ok", url, size_bytes=int(res.size_bytes or 0))
                    collected[url] = res.raw_path or ""
                    if is_seed and res.raw_path and res.raw_path.endswith(".html"):
                        html_path = res.raw_path
                elif res.status in ("skipped_robots", "skipped_duplicate"):
                    self._record("skipped", url, reason=res.status)
                else:
                    self._record("failed", url, error=str(res.error or res.status))
                self._log(f"[{src.id}] {res.status} {url}", logging.INFO if res.status != "failed" else logging.WARNING)
            if html_path and p["discover_links"] and not self._stop_event.is_set():
                try:
                    html_text = Path(html_path).read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                pdfs = discover_pdf_links(html_text, url, same_domain_only=True)
                pages = discover_health_links(html_text, url)
                before = len(seen)
                for link in pdfs + pages:
                    enqueue(link, False)
                added = len(seen) - before
                if added:
                    self._log(f"[{src.id}] discovered {added} links from {url}")
