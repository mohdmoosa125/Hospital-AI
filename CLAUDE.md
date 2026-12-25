# CLAUDE.md — Aarogyam (आरोग्यम)

Bilingual (English/Hindi, plus Hinglish queries) healthcare cost and navigation assistant for Madhya Pradesh, India. FastAPI backend + vanilla HTML/JS frontend on a single origin. Independent informational prototype: no diagnoses, prescriptions, binding quotes or live appointment slots. Emergency guidance is always `112`.

More detail: [README.md](README.md), [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [CHANGELOG.md](CHANGELOG.md), [TODO.md](TODO.md), [docs/](docs/).

## Commands (Windows, from repo root)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Run locally (http://127.0.0.1:8000, API docs at /api/docs, health at /health)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Tests and evaluations
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluate_retrieval.py
.\.venv\Scripts\python.exe benchmark_150.py
node validate_i18n.mjs          # EN/HI locale key parity
```

## Layout

- `app/main.py` — FastAPI app, routes, rate limit (120 req/min per client IP on `/api/*`), security headers/CSP, startup via `ensure_ready()`.
- `app/db.py` — validates `data/*.json`, seeds SQLite transactionally, opens it read-only. DB path: `SQLITE_DB_PATH` → `data/catalog.sqlite3` → OS temp dir.
- `app/retrieval.py` — main assistant (`/api/guide`): PII block → emergency → clinical refusal → fuzzy/Hinglish → multi-turn context → hybrid TF-IDF/LSA. `app/bhopal_directory.py` holds sourced Bhopal hospital/MRI info.
- `app/estimator.py`, `app/ranker.py`, `app/optimizer.py`, `app/schemes_engine.py`, `app/bill_analyzer.py`, `app/pdf_report.py` — estimate, compare, budget planner, scheme matching, zero-retention bill check, PDF plan.
- `app/rag/` — hybrid RAG (ChromaDB vector + BM25 + RRF). Falls back to a SQLite vector backend if `chromadb` can't import. Auto-indexes `data/final/` + catalogue on startup when the store is empty.
- `app/services/llm/` — OpenRouter gateway with deterministic fallback when `OPENROUTER_API_KEY` is unset.
- `static/` — `index.html`, `app.js`, `styles.css`, `i18n.js`, `locales/{en,hi}.js`, protected `admin.html`/`admin.js`. No build step. Calls the API with relative `/api/...` paths.
- `Scraper/` — data acquisition/cleaning pipeline that produces `data/` (its raw/quarantine/rejected output is gitignored).
- `fixtures/synthetic/` — labelled demo data used when `data/*.json` is missing (`data_mode: "synthetic_demo"`).
- `deploy/` — laptop-hosted live setup (see below).

## Data

- Committed: `data/HOSPITALS.json`, `data/MEDICAL_COSTS.json`, `data/HEALTH_SCHEMES.json`, `data/final/` (approved RAG documents). With these present, `/health` reports `data_mode: "verified_local"` (205 facilities, 52 districts).
- Generated, never commit: `data/catalog.sqlite3`, `data/chromadb/`, `data/processed/`, `data/rag/` (170 MB local embedding model).
- `MEDICAL_COSTS.json` records carry `reuse_status: "permission_not_confirmed"`; the repo is public. Don't add more third-party data without checking redistribution rights.
- Never commit `.env`, API keys, credentials or personal health data.

## Environment variables

`ADMIN_USERNAME`, `ADMIN_PASSWORD` (admin routes return 503 when unset), `OPENROUTER_API_KEY` (optional, enables LLM-written answers), `SQLITE_DB_PATH`, `CHROMA_PERSIST_DIR`, `DISABLE_RAG_AUTOLOAD`. See `.env.example`.

## Deployment

- **Current live setup:** frontend on Vercel (https://aarogyam-neon.vercel.app), backend on the owner's laptop behind a Cloudflare quick tunnel. Run `deploy\go-live.cmd`: it starts the backend on `127.0.0.1:8001` with live logs (`deploy/uvicorn-log.json`), opens the tunnel, writes `deploy/aarogyam/vercel.json` rewriting `/api/*` and `/health` to the tunnel URL, and runs `vercel deploy --prod`. The tunnel URL changes on every restart, so rerun the script after one. `deploy/aarogyam/` and `deploy/tunnel.log` are gitignored.
- **Container hosting:** `Dockerfile` (copies `app/`, `static/`, `fixtures/`, `data/`; installs Tesseract eng+hin), `render.yaml` (Render free, deploys `main`), `railway.json`.

## Conventions and gotchas

- Keep EN and HI locale keys in sync (`node validate_i18n.mjs`). Hospital names, addresses, URLs and ₹ figures stay verbatim in both languages.
- Never apply one district's prices to another district; unknown costs are never counted as zero; unknown coordinates are never `0 km`.
- The app deliberately does not log request bodies or user queries. Keep it that way.
- Strict CSP (`default-src 'self'`): no CDN scripts, fonts or inline scripts/styles in `static/`.
- Known test drift: 11 tests in `tests/test_app.py` hard-code counts from the older 91-facility dataset (e.g. `assert 205 == 91`) and fail now that the real data is committed; 18 pass, 9 skip. Update the expectations rather than the data.
- Branches: `main` (deployed by Render) and `feature/healthcare-hackathon-poc` are at the same commit; `upstream` remote is `vaibhavv0808/Aarogyam`.
