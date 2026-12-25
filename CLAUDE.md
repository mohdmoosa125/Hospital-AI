# CLAUDE.md — Aarogyam (आरोग्यम)

Bilingual (English/Hindi, plus Hinglish queries) healthcare cost and navigation assistant for Madhya Pradesh, India. FastAPI backend + vanilla HTML/JS frontend on a single origin. Independent informational prototype: no diagnoses, prescriptions, binding quotes or live appointment slots. Emergency guidance is always `112`. Questions unrelated to healthcare get "Sorry, we don't have data on that" — never a guessed answer.

More detail: [README.md](README.md), [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [CHANGELOG.md](CHANGELOG.md), [TODO.md](TODO.md), [docs/](docs/). Planning and validation reports live in `_bmad-output/` (gitignored, local only).

## Commands (Windows, from repo root)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Run locally (http://127.0.0.1:8000, API docs at /api/docs, health at /health, Care Finder at /finder)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Admin account for the hospital dashboard
.\.venv\Scripts\python.exe scripts\create_admin.py

# Tests and evaluations (set PYTHONIOENCODING=utf-8 in the shell)
.\.venv\Scripts\python.exe -m pytest -q tests Scraper\tests   # 69 passed, 9 skipped
.\.venv\Scripts\python.exe evaluate_retrieval.py              # intent accuracy + safety
.\.venv\Scripts\python.exe evaluate_rag_100.py                # RAG Hit@k/MRR; OVERWRITES docs/RAG_EVALUATION_RESULTS.json
node validate_i18n.mjs                                        # EN/HI locale key parity

# Data pipeline
.\.venv\Scripts\python.exe -m Scraper.main --mode crawl --category pricing --max-sources 3
.\.venv\Scripts\python.exe -m Scraper.main --mode validate-incremental
.\.venv\Scripts\python.exe -m Scraper.ingest_user_pdfs <folder-with-pdfs>
.\.venv\Scripts\python.exe scripts\geocode_hospitals.py
```

## Layout

- `app/main.py` — FastAPI app, routes, rate limit (120 req/min per client IP on `/api/*`), security headers/CSP, startup via `ensure_ready()`.
- `app/db.py` — validates `data/*.json`, seeds SQLite transactionally, opens it read-only. DB path: `SQLITE_DB_PATH` → `data/catalog.sqlite3` → OS temp dir.
- `app/retrieval.py` — main assistant (`/api/guide`): PII block → emergency → clinical refusal → out-of-scope gate → fuzzy/Hinglish → multi-turn context → hybrid TF-IDF/LSA. The out-of-scope gate fires only when nothing medical is recognised (no service, specialty, district, hospital, scheme/bill/plan words, no follow-up) and `care_assistant.classify()` says off-topic. `app/bhopal_directory.py` holds sourced Bhopal hospital/MRI info.
- `app/orchestrator.py` — wraps guide answers with RAG citations and optional LLM rewriting. Fixed safety replies (`block_pii`, `emergency`, `urgent_clinical_advice`, `refuse_clinical`, `out_of_scope`) are never rewritten by the LLM.
- `app/estimator.py`, `app/ranker.py`, `app/optimizer.py`, `app/schemes_engine.py`, `app/bill_analyzer.py`, `app/pdf_report.py` — estimate, compare, budget planner, scheme matching, zero-retention bill check (arithmetic + duplicate charges + informational CGHS benchmark), PDF plan. Distinct diagnostic tests at one hospital add up; alternative clinicians for the same consultation are blocked from summing.
- `app/rag/` — hybrid RAG (ChromaDB vector + BM25 + RRF + reranker using `authority_score`/`quality_score` metadata). Falls back to a SQLite vector backend if `chromadb` can't import. Auto-indexes `data/final/` + catalogue on startup when the store is empty; `index_final_documents()` is incremental (skips unchanged chunks). Only real `http(s)` URLs are shown as sources.
- `app/services/llm/` — OpenRouter-compatible gateway with deterministic fallback. Works with a local Ollama server when `OPENROUTER_BASE_URL` points at `http://127.0.0.1`/`localhost` (no key needed, no PII scrubbing since nothing leaves the machine).
- **Care Finder:** `app/care_assistant.py` (emergency → healthcare-only filter → no diagnosis/prescription → rate questions → DB discovery or RAG info), `app/admin_store.py` (writable `data/admin.sqlite3`: users/sessions, hospital overrides, doctors + availability, facility status, audit), `app/care_api.py` (`/api/assistant/chat`, `/api/finder/*`, `/api/geocode`, `/api/hadmin/*`, `/api/reference/*`), `app/scraper_job.py` (background crawl → validate → incremental index). Pages: `/finder` (`static/finder.*`, Leaflet vendored in `static/vendor/leaflet`), `static/admin.html` (hospital dashboard), `static/audit.html` (evidence audit).
- **Government reference rates:** `Scraper/ingest_user_pdfs.py` parses CGHS 2025 (pdfplumber table cells; tiers X/Y/Z; Bhopal, Indore, Jabalpur, Gwalior, Ujjain = Y, rest of MP = Z) and the AIIMS Bhopal rate list into `data/reference/`, checks the circular's rules (Non-NABH = NABH − 15%, Super = NABH or +15%, Y = X − 10%, Z = X − 20%), dedupes PDFs by normalised page hash and writes approved RAG docs (`doc_usr_*`). Hospital facts from user sheets are compared with `HOSPITALS.json` and stored as an unverified supplement; `HOSPITALS.json` is not modified. `app/reference_rates.py` serves the lookups. These are reimbursement ceilings and public-institute charges, never quotes.
- **Coordinates:** `scripts/geocode_hospitals.py` fills missing coordinates from OpenStreetMap Nominatim (1 req/s, generic User-Agent, cached in `data/processed/geocode_cache.json`). A match must be inside MP, name the district, share the hospital's distinctive name words and not add a facility type (Ayush, dental, a doctor's name). Accepted points get `coordinate_status: osm_geocoded_approx` + `coordinate_source` and are shown as approximate. Verified coordinates are never overwritten. Current: 40/205 (4 verified + 36 approximate).
- **Voice:** `bindVoice()` in `static/app.js` uses the Web Speech API. `setMic(state)` (idle → requesting → listening → hearing → thinking → speaking) drives the mic buttons and the full-screen overlay `#voice-overlay` (orb + bars). Mic level comes from a local Web Audio `AnalyserNode` (never recorded or sent); orb/bar sizes are set through CSSOM, which the CSP allows. `prefers-reduced-motion` disables the motion.
- Excluded by scope (do not re-add): medical report summarization, document OCR, ML cost prediction, AI journey planning.
- `static/` — `index.html`, `app.js` (ES module), `styles.css`, `i18n.js`, `locales/{en,hi}.js`. No build step. Calls the API with relative `/api/...` paths.
- `Scraper/` — crawl → validate → dedupe pipeline producing `data/final/`. Respects robots.txt and rate limits, never bypasses logins/403s, verifies TLS against the OS trust store (`truststore`). Validation ledger and reports in `Scraper/reports/`; raw/quarantine/rejected output is gitignored. License labels must be on the validator allow-list (use `official_public_reference` for government sites).
- `fixtures/synthetic/` — labelled demo data used when `data/*.json` is missing (`data_mode: "synthetic_demo"`).
- `deploy/` — laptop-hosted live setup (see below).

## Data

- Committed: `data/HOSPITALS.json`, `data/MEDICAL_COSTS.json`, `data/HEALTH_SCHEMES.json`, `data/final/` (approved RAG documents), `data/reference/` (CGHS/AIIMS rates, Bhopal supplement). With these present, `/health` reports `data_mode: "verified_local"` (205 facilities, 52 districts).
- `.gitignore` has `data/**`: tracked files stay tracked, but **new files under `data/` must be added with `git add -f`** or they silently stay local.
- Generated, never commit: `data/catalog.sqlite3`, `data/admin.sqlite3`, `data/chromadb/`, `data/processed/`, `data/rag/` (170 MB local embedding model).
- `MEDICAL_COSTS.json` records carry `reuse_status: "permission_not_confirmed"`; the repo is public. Don't add more third-party data without checking redistribution rights.
- User-supplied sheets are unverified: disease case counts must never be ranked; doctor availability stays `not_confirmed` until a hospital admin confirms it.
- Never commit `.env`, API keys, credentials, personal health data or `.agents/` (local agent tooling with MCP/settings files).

## Environment variables

`ADMIN_USERNAME`, `ADMIN_PASSWORD` (admin routes return 503 when unset), `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL` (OpenRouter `https://…` or local Ollama `http://127.0.0.1:…`), `OPENROUTER_MODEL`, `OPENROUTER_FALLBACK_MODEL`, `OPENROUTER_TEMPERATURE`, `OPENROUTER_MAX_TOKENS`, `OPENROUTER_TIMEOUT_SECONDS`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `SQLITE_DB_PATH`, `CHROMA_PERSIST_DIR`, `DISABLE_RAG_AUTOLOAD`. See `.env.example`. Tests that depend on the LLM base URL must set it themselves (a local Ollama `.env` otherwise changes their behaviour).

## Deployment

- **Current live setup:** frontend on Vercel (https://aarogyam-neon.vercel.app), backend on the owner's laptop behind a Cloudflare quick tunnel. Run `deploy\go-live.cmd`: it starts the backend on `127.0.0.1:8001` with live logs (`deploy/uvicorn-log.json`, window "Aarogyam backend - live logs"), opens the tunnel, writes `deploy/aarogyam/vercel.json` (rewrites `/api/*` and `/health` to the tunnel, `/finder` to `/static/finder.html`; CSP allows `https://tile.openstreetmap.org` for map tiles) and runs `vercel deploy --prod`.
- **Gotcha:** if port 8001 is already in use, `go-live` reuses that backend, which may be running old code. After backend changes, stop the process on port 8001 and start a fresh one; after frontend changes, copy `static/` into `deploy/aarogyam/` and redeploy (the tunnel URL in `vercel.json` stays valid while the tunnel window is open).
- The tunnel URL changes on every restart, so rerun the script after one. `deploy/aarogyam/` and `deploy/tunnel.log` are gitignored.
- **Container hosting:** `Dockerfile` (copies `app/`, `static/`, `fixtures/`, `data/`; no Tesseract since OCR is out of scope), `render.yaml` (Render free, deploys `main`), `railway.json`.

## Conventions and gotchas

- Keep EN and HI locale keys in sync (`node validate_i18n.mjs`). Hospital names, addresses, URLs and ₹ figures stay verbatim in both languages.
- Never apply one district's prices or hospitals to another district (the "nearest" pool falls back to the conversation district); unknown costs are never counted as zero; unknown coordinates are never `0 km`.
- The app deliberately does not log request bodies or user queries. Keep it that way.
- Strict CSP (`default-src 'self'`): no CDN scripts, fonts or inline scripts/styles in `static/` (CSSOM changes from JS are fine).
- Tests: `tests/test_app.py` derives expected counts from `data/*.json` (no hard-coded facility counts); `tests/test_mvp.py` covers the Care Finder, reference rates and the out-of-scope gate.
- Git: commit as `-c user.name="Aarogyam Developer" -c user.email="developer@localhost"`. `main` (deployed by Render) and `feature/healthcare-hackathon-poc` are kept at the same commit (push the feature branch, then `feature/healthcare-hackathon-poc:main` as a fast-forward); `upstream` remote is `vaibhavv0808/Aarogyam`.
