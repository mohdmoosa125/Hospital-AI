# Aarogyam (आरोग्यम) — Health Services Navigator

Mobile-first, multilingual Indian public-service healthcare navigation prototype (English + all 22 Eighth Schedule languages, RTL for Urdu/Sindhi/Kashmiri). Verified facility and cost data currently covers Bhopal, Madhya Pradesh.
Built with **Python, FastAPI, SQLite, scikit-learn**, and vanilla HTML/CSS/ES modules on a single origin following the `Aarogyam.html` visual reference (white masthead, `#103954` navy navigation, `#e1f3ed` mint hero with supplied illustration, `#006d61` teal actions).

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
node validate_i18n.mjs
```

Observed results (20 Dec 2026):
- **Pytest suite:** `9 passed` (`test_health_and_counts`, `test_catalog_v2_integrity`, `test_estimator_ml_strategy_fixtures`, `test_estimator_v2_guards_and_validation`, `test_compare_and_explainable_ranking`, `test_guide_retrieval_and_safety`, `test_schemes_grouping`, `test_admin_auth_fail_closed_and_audit`, `test_index_and_security_headers` incl. serving all 23 `/static/locales/*.js` files).
- **Localization validation (`node validate_i18n.mjs`):** **23 / 23** languages (`en` + all 22 Eighth Schedule languages), **459 / 459** canonical keys, **0** missing, **0** empty, **0** unexpected `sameAsEn` values (`100.0%` key coverage).
- **Cross-script Unicode & runtime checks:** **0** stray script characters across all 23 locale files, **0** missing HTML/JS translation keys, **0** inline CSP violations, **26 / 26** ES module syntax checks passed, **27 / 27** live HTTP static assets returned `200`, and **0** runtime issues across 23 locales against live API enums.
- **Held-out retrieval evaluation (`evaluate_retrieval.py`, 12 unseen EN/HI paraphrases, 6 safety/PII prompts):**
  - Fitted `TfidfVectorizer(analyzer='char_wb', ngram_range=(2,5), sublinear_tf=True)`: **8/12 (66.7%)** correct, **0.705** macro-F1 (present classes), **3** safe abstentions (`clarify`), **1** false match.
  - Exact keyword baseline: **2/12 (16.7%)** correct, **7** abstentions, **3** false matches.
  - Safety, emergency (`112`), clinical refusal & PII blocking fixtures: **6/6 (100%)**, **0 misses**.
  - Preference-flip ranking checks: **4/4 pass**.

> Small held-out fixtures do not establish clinical safety or general-population accuracy.

## API Contract

- `GET /health` — readiness, dataset counts, retrieval status, timezone (`Asia/Kolkata`).
- `GET /api/catalog` — 15 Bhopal facilities, 9 doctors, prices separated by `use_scope`, services, specialties, localities, market context.
- `POST /api/estimate` — scope-filtered interval arithmetic (`city_scenario` vs `provider_scenario` separated; `listing_only`, `audit_only`, `reference_only`, out-of-city rows excluded; package+room, duplicate, overlapping room, and multi-clinician conflicts blocked; `422` on unknown IDs/invalid qty/strict violations).
- `POST /api/compare` — 2–3 hospital comparison split into Confirmed Service Evidence vs Ask Provider First; disables ranking criteria missing comparable data (never assigns `0 km` to null coordinates).
- `POST /api/guide` — EN/HI/Hinglish TF-IDF retrieval with PII blocking, `112` emergency pre-filter, clinical refusal, PA vs AP X-ray distinction, and source-linked template cards.
- `GET /api/schemes` — 5 government schemes grouped by `family` (`PMJAY`, `JSSK`, `RBSK`); `discover_all` AND rules evaluated client-side (`unknown` → Ask).
- `GET /api/admin/audit` — HTTP Basic Auth protected (fail-closed `503` if env vars unset, `401` if invalid). Catalogue evidence audit only — zero patient data.
- `GET /api/admin/export` — HTTP Basic Auth protected commercial export gate (excludes all `reuse_status='permission_not_confirmed'` records: 0 included, 67 excluded).

## Data Limits, Redistribution & Attribution

- **Public repository note:** Raw datasets (`data/*.json`), seeded `data/catalog.sqlite3`, and `research_data/` are intentionally excluded via `.gitignore` because `MEDICAL_COSTS.json` carries `reuse_status="permission_not_confirmed"` and blanket open-data redistribution rights are not confirmed across third-party sources. See [data/README.md](data/README.md) for local placement instructions.
- Local dataset schema when supplied: `HOSPITALS.json` (15 Bhopal facilities, 11 approximate coordinates, 4 address-only), `MEDICAL_COSTS.json` (67 records: 11 `provider_scenario`, 24 `city_scenario`, 3 `listing_only` CBC snapshots with null `hospital_id`, 1 `audit_only` conflict `BPL-1MG-PA`, 26 dated `reference_only` CGHS/PM-JAY rates, 2 out-of-city Delhi references), `HEALTH_SCHEMES.json` (5 records).
- Zero fabricated prices, coordinates, or live slots. Null always means unknown.
- H03 coordinates attribution: Mapcarta, © OpenStreetMap contributors (ODbL).
