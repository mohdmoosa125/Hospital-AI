# Project Audit — Aarogyam (आरोग्यम)

**Audit Date:** 2026-12-21  
**Repository Root:** `C:\projects\hospital system\Aarogyam`  
**Audit Scope:** Complete inspection of backend (`app/`), frontend (`static/`), data/fixtures (`data/`, `fixtures/`), tests (`tests/`), benchmarks (`benchmark_150.py`, `evaluate_retrieval.py`), deployment (`Dockerfile`, `render.yaml`, `railway.json`), environment (`.venv`), and existing docs (`docs/`).

---

## 1. Executive Summary

Aarogyam is an independent, single-origin FastAPI + vanilla ES-module healthcare cost optimization and navigation platform targeting all 55 districts of Madhya Pradesh (EN/HI/Hinglish). The **deterministic core** (cost interval estimator, explainable ranker, smart budget optimizer, rule-based scheme engine, zero-retention bill analyzer, and safety guards in `retrieval.py`) is well-engineered and passes all 21 executable tests (10 skipped due to absent private `data/*.json` and local Tesseract binary).

However, the **AI, RAG, data-ingestion, and LLM layers are currently incomplete stubs**:
- `app/services/llm/openrouter_client.py` is a 36-line stub that only picks index `0` or `1` between two prewritten labels on two hardcoded topics. It is **not** called by `app/orchestrator.py`.
- `app/orchestrator.py` hardcodes `mode="deterministic_demo"` and only adds narrow knee/orthopaedics and Bhopal directory lookups.
- There is **no** `Scraper/` pipeline, **no** PDF validation/quarantine/final separation, **no** structured chunking, **no** ChromaDB service layer, **no** BM25+vector hybrid retrieval, and **no** PostgreSQL schema/migration files.
- `data/rag/` contains an unused 90 MB ONNX model (`minilm.tar.gz` / `onnx/model.onnx`) and a 30-page scanned PDF (`delhi-panel.pdf`, empty native text on page 0).
- `data/*.json` (`HOSPITALS.json`, `MEDICAL_COSTS.json`, `HEALTH_SCHEMES.json`) are intentionally gitignored and absent locally, so the running app currently boots in **`synthetic_demo`** mode (10 synthetic facilities, 1 doctor, 29 prices, 1 scheme across 2 districts).

---

## 2. Inventory & Status Matrix

| Module / Area | Status | Lines | Decision | Notes |
| --- | --- | --- | --- | --- |
| `static/index.html`, `styles.css`, `app.js`, `i18n.js`, `locales/*.js` | **Working** | ~3,500+ | **PRESERVE** | CSP-safe, EN/HI, 9 tabs, `#103954`/`#e1f3ed`/`#006d61` palette. Minor additive display hooks only for RAG citations & LLM mode. |
| `static/admin.html`, `admin.js` | **Working** | — | **PRESERVE** | Unlinked HTTP Basic Auth audit route (fail-closed `503`). |
| `app/main.py` | **Working** | 736 | **ENHANCE** | FastAPI single origin, rate limiter (120/60s), CSP headers. Add RAG health/search/ingest & orchestrator integration endpoints. |
| `app/db.py` | **Working** | 612 | **REUSE + EXTEND** | Transactional SQLite seeding + read-only URI mode. Add PostgreSQL schema & adapter (`app/db_postgres.sql`, `app/rag/pg_schema.py`). |
| `app/estimator.py` | **Working** | 568 | **REUSE** | Scope-isolated interval math, package+room double-counting guard. |
| `app/ranker.py` | **Working** | 502 | **REUSE** | Separates confirmed vs ask-first evidence, disables missing criteria. |
| `app/optimizer.py` | **Working** | 538 | **REUSE** | Multi-criteria constrained budget optimizer. |
| `app/schemes_engine.py` | **Working** | 331 | **REUSE** | Rule-based matcher for PM-JAY, MP Niramayam, PM-JAY 70+, JSSK, MP RBSK. |
| `app/bill_analyzer.py` | **Working** | 483 | **REUSE** | Zero-retention in-memory parser + PII redaction + Tesseract wrapper. |
| `app/pdf_report.py` | **Working** | 188 | **REUSE** | Zero-dependency PDF-1.4 care plan report generator. |
| `app/reports.py` | **Partial** | 72 | **REUSE** | Bounded 1–4 page CBC PDF extractor (`pypdfium2`). Public route lacks patient auth. |
| `app/bhopal_directory.py` | **Working** | 100 | **REUSE** | 8 real public Bhopal hospitals + Jan 2025 JP Hospital MRI rates. |
| `app/retrieval.py` | **Working** | 1,312 | **REUSE + EXTEND** | Strong safety gates (PII, emergency 112, clinical refusal), Hinglish + RapidFuzz + char TF-IDF + word LSA. |
| `app/orchestrator.py` | **Incomplete** | 95 | **REPLACE / REFACTOR** | Hardcodes `deterministic_demo`. Replace with central modular Healthcare Orchestrator routing safety → structured SQLite/Postgres → hybrid RAG → OpenRouter. |
| `app/services/llm/*` | **Stub** | 55 | **REPLACE** | 36-line `choose(topic, options)` stub. Replace with full OpenRouter gateway (retries, backoff, fallback, token/latency tracking, caching, structured output). |
| `Scraper/` | **Missing** | 0 | **CREATE** | Complete source-driven acquisition, validation, quality scoring, dedup, extraction, cleaning pipeline. |
| `data/final/`, `data/processed/`, `data/quarantine/` | **Missing** | 0 | **CREATE** | Strict separation between unvalidated `Scraper/raw_data/` and approved RAG inputs. |
| `app/rag/` (ChromaDB + Hybrid + Rerank) | **Missing** | 0 | **CREATE** | Chunking, multilingual embeddings, persistent ChromaDB (7 collections), BM25 + vector + RRF + reranker. |
| `tests/` | **Partial** | 749 | **EXTEND** | 21 passed, 10 skipped. Add comprehensive Scraper, validation, regex, chunking, ChromaDB, hybrid retrieval, OpenRouter, safety, and 100-query evaluation tests. |

---

## 3. Environment & Installed Dependencies

- **Python:** 3.12.10 (`Aarogyam\.venv\Scripts\python.exe`)
- **Disk Space:** `C:\` has **377.7 GB free** (out of 489.5 GB total) — sufficient for progressive 10 GB target.
- **Already Installed (key packages):**
  - Web/API: `fastapi==0.168.3`, `uvicorn==0.58.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `python-dotenv==1.2.4`, `httpx==0.29.0`, `tenacity==9.2.1`, `python-multipart==0.0.37`
  - Vector/ML/NLP: `chromadb==1.5.9`, `onnxruntime==1.32.0`, `tokenizers==1.0.0`, `huggingface_hub==2.8.0`, `scikit-learn==1.6.1`, `numpy==2.2.6`, `scipy==1.15.3`, `RapidFuzz==4.0.1`
  - PDF/Images/Data: `pypdfium2==5.15.2`, `pillow==13.0.0`, `pytesseract==0.3.13`, `PyYAML==6.0.5`, `requests==2.34.2`
  - Testing/QA: `pytest==9.2.0`, `playwright==1.66.1`
- **Missing System Binaries:**
  - `tesseract`: **Not installed** on this Windows host (installed in Linux `Dockerfile` via `tesseract-ocr`, `tesseract-ocr-eng`, `tesseract-ocr-hin`).
  - `git`, `docker`: **Not installed** on PATH in this environment.
- **Environment Variables:** `OPENROUTER_API_KEY` is currently **not set**.
- **Missing Optional Libraries (evaluate before installing):** `rank-bm25`, `pymupdf`, `pdfplumber`, `langdetect`/`fasttext` — note we can implement fast zero-dependency Okapi BM25 directly in Python (`app/rag/bm25.py`) and use `pypdfium2` + `onnxruntime` + `chromadb` without heavy fragile installs, avoiding Windows AppControl DLL blocks previously seen with `scikit-learn 1.10`.

---

## 4. Security & Privacy Findings

1. **Good:** Strict CSP (`default-src 'self'; script-src 'self'`), `Cache-Control: no-store` on API responses, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, fail-closed HTTP Basic Auth on `/api/admin/*`, PII blocking without echoing input, zero-retention in-memory bill analysis.
2. **Issue — `.gitignore` gaps:** Does not yet ignore `Scraper/raw_data/`, `Scraper/rejected/`, `Scraper/quarantine/`, `Scraper/logs/`, `data/chromadb/`. Must be updated before committing.
3. **Issue — `/api/medical-documents/summarize`:** Checks `x-sample-consent: yes` header but has no patient authentication or hardened sandbox; keep explicit non-PII warning and avoid sending raw patient documents to external LLMs.
4. **Issue — Rate limiting:** In-memory per-IP bucket in `app/main.py` works for single-process POC, resets on restart, and does not cover multi-worker deployments behind a proxy without trusting forwarded headers.
5. **Issue — Synthetic data transparency:** Currently runs `synthetic_demo` because `data/*.json` are excluded. Any RAG-grounded response must clearly tag `source_type`, `verification_status`, and `data_mode`.

---

## 5. Verification Baseline

- `pytest -v` (inside `Aarogyam/`): **21 passed, 10 skipped** in 17.94s.
- Skipped tests: 9 in `test_app.py` (require private `data/*.json` verified catalog) + 1 in `test_poc.py` (`test_scan`, requires Tesseract binary).
- `node validate_i18n.mjs`: run and tracked in `IMPLEMENTATION_PROGRESS.md`.
- `data/rag/pdfs/delhi-panel.pdf`: 30 pages, 3.58 MB; page 0 returned empty native text (scanned image PDF — OCR required for text extraction).
