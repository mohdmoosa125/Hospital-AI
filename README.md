# Aarogyam (आरोग्यम) — Health Services Navigator

Mobile-first **English & Hindi** (plus Hinglish query support) public-service healthcare navigator covering **all 55 districts of Madhya Pradesh**.
Built with **Python, FastAPI, SQLite, RapidFuzz, scikit-learn**, and vanilla HTML/CSS/ES modules on a single origin following the `Aarogyam.html` visual reference (white masthead, `#103954` navy navigation, `#e1f3ed` mint hero, `#006d61` teal actions).

> **Disclaimer:** Independent informational demo — not affiliated with any government body. Provides no diagnoses, prescriptions, dosages, test selection, binding quotes, or live appointment slots. For any emergency in India, call **112**.

## Local Setup & Run

```powershell
# From repository root (PowerShell)
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Optional: set ephemeral credentials to enable the read-only Admin Audit route
$env:ADMIN_USERNAME = "<your-admin-username>"
$env:ADMIN_PASSWORD = "<choose-a-strong-random-password>"

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` (patient interface). Protected administrator audit UI lives separately at `http://127.0.0.1:8000/static/admin.html` (not linked from the patient navigation). Health check: `GET /health`. API docs: `GET /api/docs`.

### Render Deployment

`render.yaml` is included:
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`
- Set `ADMIN_USERNAME` and `ADMIN_PASSWORD` in Render dashboard env vars (never commit secrets).

## Verification & Observed Results

Run automated checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe evaluate_retrieval.py
.\.venv\Scripts\python.exe benchmark_100.py
.\.venv\Scripts\python.exe benchmark_150.py
node validate_i18n.mjs
```

Observed results (20 Dec 2026):
- **Pytest suite:** `12 passed` (all routes, `data_mode: "verified_local"`, synthetic fallback DB init, multi-turn contextual queries, all 55 MP districts, zero cross-district price/URL leakage, estimator safeguards, ranking, safety/PII checks, schemes, fail-closed admin auth, EN/HI-only locale serving & removed-locale `404` checks).
- **160-query genuinely new benchmark (`benchmark_150.py`):** **153 / 160 (95.6%)** overall:
  - 130 new intent queries (EN/HI/Hinglish/heavy typos/incomplete/all 10 MP divisions): **123 / 130 (94.6%)**, `6` wrong, `1` abstention vs keyword baseline **58 / 130 (44.6%)**.
  - Safety (emergency `112`, PII blocking, clinical refusal): **12 / 12 (100%)**.
  - Ambiguity clarification: **6 / 6 (100%)**.
  - Multi-turn context (`in dono mein sasta kaun hai`, `iska total kharcha`, `mere paas wala batao`, `wahan cbc kitne ka hai`): **12 / 12 (100%)**.
  - Cross-district price/URL leak checks (`8` districts): **0 leaks**.
- **112-query benchmark (`benchmark_100.py`):** **108 / 112 (96.4%)**, intent **90 / 94 (95.7%)**, safety **10 / 10**, context **4 / 4**, `0` leaks.
- **Original 12-query held-out benchmark (`evaluate_retrieval.py`):** **11 / 12 (91.7%)**, **0.971** macro-F1, **6 / 6** safety (up from **66.7%** baseline).
- **Localization validation (`node validate_i18n.mjs`):** **2 / 2** active languages (`en`, `hi`), **496 / 496** canonical keys, **0** missing/empty/`sameAsEn` (`100.0%` coverage).
- **CSP & syntax checks:** **0** inline `style=`/`on*=` violations across static HTML/JS; **5 / 5** ES module syntax checks passed.

> Small held-out fixtures do not establish clinical safety or general-population accuracy.

## API Contract

- `GET /health` — readiness, dataset counts, retrieval status, timezone (`Asia/Kolkata`).
- `GET /api/districts` — all 55 official Madhya Pradesh districts with division, Hindi name, official `.nic.in` portal URL, facility count, geocoded count, and verified price count.
- `GET /api/catalog` — 91 verified MP facilities across all 55 districts (23 verified approximate coordinates), 20 doctors, 76 price records separated by `use_scope` and `district`, localities, cities, specialties, and `source_metadata.data_mode`.
- `POST /api/estimate` — scope-filtered interval arithmetic (`city_scenario` vs `provider_scenario` separated; `listing_only`, `audit_only`, `reference_only`, out-of-city rows excluded; package+room, duplicate, overlapping room, and multi-clinician conflicts blocked; `422` on unknown IDs/invalid qty/strict violations).
- `POST /api/compare` — 2–3 hospital comparison split into Confirmed Service Evidence vs Ask Provider First; disables ranking criteria missing comparable data (never assigns `0 km` to null coordinates).
- `POST /api/guide` — offline hybrid RapidFuzz + char TF-IDF + word LSA retrieval (EN/HI/Hinglish), PII blocking, `112` emergency pre-filter, clinical refusal, PA vs AP X-ray distinction, district-scoped zero-leakage lookup, and multi-turn conversation `context`.
- `GET /api/schemes` — 5 government schemes grouped by `family` (`PMJAY`, `JSSK`, `RBSK`); `discover_all` AND rules evaluated client-side (`unknown` → Ask).
- `GET /api/admin/audit` — HTTP Basic Auth protected (fail-closed `503` if env vars unset, `401` if invalid). Catalogue evidence audit only — zero patient data.
- `GET /api/admin/export` — HTTP Basic Auth protected commercial export gate (excludes all `reuse_status='permission_not_confirmed'` records: 0 included, 67 excluded).

## Data Limits, Redistribution & Attribution

- **Public repository & synthetic fallback:** Raw datasets (`data/*.json`), seeded `data/catalog.sqlite3`, and `research_data/` remain excluded via `.gitignore` because `MEDICAL_COSTS.json` carries `reuse_status="permission_not_confirmed"`. Clearly labelled **synthetic demo fixtures** live under [fixtures/synthetic/](fixtures/synthetic/README.md) (`data_mode: "synthetic_demo"`) so fresh clones, CI, and deployments initialize SQLite automatically without crashing.
- Local dataset schema when supplied: `HOSPITALS.json` (**91** verified facilities across all **55** MP districts: 15 original Bhopal + 76 MP district hospitals, government medical colleges, civil hospitals, CHC HQs, and major private/trust hospitals; **20** verified doctors; **23** approximate verified coordinates, **68** address-only), `MEDICAL_COSTS.json` (**76** records: 15 `provider_scenario`, 24 Bhopal `city_scenario`, 8 `listing_only` CBC snapshots across Bhopal/Indore/Gwalior/Jabalpur/Ujjain with null `hospital_id`, 1 `audit_only` conflict `BPL-1MG-PA`, 26 dated `reference_only` CGHS/PM-JAY rates, 2 out-of-city Delhi references), `HEALTH_SCHEMES.json` (5 records).
- Zero fabricated prices, coordinates, or live slots. Bhopal prices are never applied to other districts. Null always means unknown.
- H03 coordinates attribution: Mapcarta, © OpenStreetMap contributors (ODbL).
