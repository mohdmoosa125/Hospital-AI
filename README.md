# Aarogyam (आरोग्यम) — Healthcare Cost Optimization & Navigation Platform

Mobile-first **English & Hindi** (plus Hinglish query support) public-service healthcare cost optimization and navigation platform covering **all 55 districts of Madhya Pradesh**.
Built with **Python, FastAPI, SQLite, RapidFuzz, scikit-learn, Pillow/pytesseract**, and vanilla HTML/CSS/ES modules on a single origin (`#103954` navy navigation, `#e1f3ed` mint hero, `#006d61` teal actions).

> **Disclaimer:** Independent informational prototype — not affiliated with any government body. Provides no diagnoses, prescriptions, dosages, test selection, guaranteed savings, legal eligibility decisions, binding quotes, or live appointment slots. For any emergency in India, call **112**.

## Key Capabilities (`v0.7.0`)

1. **Smart Budget Planner (`/api/optimize`)** — Constrained multi-criteria optimization across verified cost fit (`0.40`), evidence strength (`0.25`), browser Haversine distance (`0.20`), and facility preference (`0.15`), dynamically redistributing inactive weights when GPS or preference is unset. Blocks package+room double-counting, separates city ranges & unpriced alternatives, surfaces relevant schemes without deducting unverified benefits, and sends chosen options directly to your care journey.
2. **Personalized Healthcare Journey (`My Plan`)** — Consent-gated, session-only chronological vertical timeline covering consultations, appointments, tests, procedures, follow-ups, and expenses; editable notes & milestones, 7-day/overdue reminder strip, target budget cap tracker, generic `.ics` calendar export, **downloadable PDF report** (`POST /api/plan/report.pdf`, zero retention), and **printable summary** (`@media print`).
3. **Rule-Based Government Scheme Matching (`/api/schemes/match`)** — Evaluates `PMJAY`, `MP_NIRAMAYAM`, `PMJAY_70`, `JSSK`, and `MP_RBSK` using age, state, household category, care need, and existing cover. Displays transparent rule-by-rule status (`Possible match` / `Verify officially` / `Unlikely by rule` / `Outside state scope`), exclusions, step-by-step official desk guidance, and verification links — never guarantees eligibility or deducts benefits automatically.
4. **Zero-Retention Medical Bill Check (`/api/bills/analyze`)** — In-memory parser (plus local **Tesseract OCR** when installed, included in `Dockerfile`) with 3 clearly labelled **`[SYNTHETIC]`** demo bills, PII redaction, and non-accusatory flags for possible duplicates, arithmetic mismatches, unexplained generic labels, and same-district published benchmark differences. Never retains uploaded files or sends documents externally.
5. **Hospital Directory, Estimator, Compare & Hybrid Assistant** — Offline CSP-safe SVG coordinate map (`23` pinned facilities across 11 districts, `91` total across all `55/55` MP districts), scope-isolated cost interval arithmetic, side-by-side comparison, and multi-turn RapidFuzz + char TF-IDF + word LSA assistant.

## Architecture Diagram

```mermaid
flowchart LR
    U["Browser (EN / HI / Hinglish)<br/>Vanilla ES Modules · Strict CSP · Offline SVG Map"]
    U -->|"/api/optimize"| OPT["Smart Budget Optimizer<br/>app/optimizer.py"]
    U -->|"/api/schemes/match"| SCH["Rule-Based Scheme Engine<br/>app/schemes_engine.py"]
    U -->|"/api/bills/analyze (RAM only)"| BILL["Zero-Retention Bill Analyzer<br/>app/bill_analyzer.py + Tesseract"]
    U -->|"/api/estimate"| EST["Cost Estimator<br/>app/estimator.py"]
    U -->|"/api/compare"| CMP["Comparison Engine<br/>app/ranker.py"]
    U -->|"/api/guide"| NLP["Hybrid NLP Assistant<br/>RapidFuzz + TF-IDF + LSA"]
    U -->|"Session Memory Only"| PLAN["My Plan & Journey Timeline<br/>.ics + Print Summary"]

    OPT --> DB[("SQLite (read-only)<br/>data/*.json OR fixtures/synthetic/")]
    SCH --> DB
    BILL --> DB
    EST --> DB
    CMP --> DB
    NLP --> DB

    ADM["Protected Admin Audit<br/>/static/admin.html (HTTP Basic Auth)"] --> DB
```

## Deliverable Documentation

- **Verified AI Evaluation Report:** [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) (`benchmark_150.py` `95.6%`, `benchmark_100.py` `96.4%`, `evaluate_retrieval.py` `91.7%` vs `66.7%` baseline, plus all 7 remaining intent failures listed honestly)
- **Dataset Coverage & Governance:** [docs/DATASET_COVERAGE.md](docs/DATASET_COVERAGE.md) (`91` facilities, `20` doctors, `23` geocoded, `76` prices, `55/55` MP districts, synthetic fallback policy)
- **90-Second Judge Demo, 8-Slide Deck & Limitations:** [docs/PRESENTATION_AND_DEMO.md](docs/PRESENTATION_AND_DEMO.md)
- **Project History & Roadmap:** [CHANGELOG.md](CHANGELOG.md) · [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) · [TODO.md](TODO.md)

## Local Setup & Run

```powershell
# From repository root (PowerShell)
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Optional: enable protected read-only Admin Audit route (/static/admin.html)
$env:ADMIN_USERNAME = "<your-admin-username>"
$env:ADMIN_PASSWORD = "<choose-a-strong-random-password>"

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Fresh clones without restricted `data/*.json` auto-initialize SQLite from [`fixtures/synthetic/`](fixtures/synthetic/README.md) (`data_mode: "synthetic_demo"` in `GET /health`).
- Health check: `GET /health` · API docs: `GET /api/docs` · Admin audit (unlinked, fail-closed `503` if env vars unset): `/static/admin.html`.

## Production Deployment (Docker / Railway / Render)

- **`Dockerfile`** builds `python:3.12-slim` with `tesseract-ocr`, `tesseract-ocr-eng`, and `tesseract-ocr-hin` installed locally, runs as non-root `appuser`, auto-initializes SQLite, exposes `$PORT`, and checks `/health`.
- **`.dockerignore`** strictly excludes `data/*.json`, `data/*.sqlite3*`, `research_data/`, `.env*`, and `.venv/`.
- **`railway.json`** configures Dockerfile build + `/health` readiness + `ON_FAILURE` restart policy.
- **`render.yaml`** deploys the same `Dockerfile` cleanly on **Render Free Web Service** (`runtime: docker`, `plan: free`, `branch: main`, `autoDeploy: true`, `SQLITE_DB_PATH=/tmp/aarogyam/catalog.sqlite3`, `healthCheckPath: /health`).
- **Persistence & Read-Only Hosts:** SQLite resolves `SQLITE_DB_PATH` → `data/catalog.sqlite3` → OS temp dir (`/tmp/aarogyam/catalog.sqlite3`) and initializes lazily if cold. Render Free uses ephemeral disk storage (and spins down after inactivity), so SQLite automatically re-seeds from `fixtures/synthetic/` on every startup (public repo omits restricted third-party `data/*.json`). The UI displays a visible synthetic-demo banner whenever `data_mode == "synthetic_demo"`.
- **Required secret env vars in hosting dashboard (never committed):** `ADMIN_USERNAME`, `ADMIN_PASSWORD`.
- **Live Deployed URL:** *Deploying via Render Free Web Service.*

## Verification Commands

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe evaluate_retrieval.py
.\.venv\Scripts\python.exe benchmark_100.py
.\.venv\Scripts\python.exe benchmark_150.py
node validate_i18n.mjs
```

## API Summary

- `GET /health` — readiness, `data_mode` (`verified_local` / `synthetic_demo`), dataset counts, timezone (`Asia/Kolkata`).
- `GET /api/districts` · `GET /api/catalog` · `GET /api/schemes`
- `POST /api/optimize` — constrained multi-criteria budget planner
- `POST /api/schemes/match` — rule-based scheme eligibility screening
- `GET /api/bills/samples` · `POST /api/bills/analyze` — zero-retention bill consistency & OCR check
- `POST /api/estimate` — scope-filtered interval cost estimator
- `POST /api/compare` — side-by-side explainable comparison
- `POST /api/guide` — hybrid EN/HI/Hinglish multi-turn assistant
- `GET /api/admin/audit` · `GET /api/admin/export` — HTTP Basic Auth protected audit & rights-filtered export
