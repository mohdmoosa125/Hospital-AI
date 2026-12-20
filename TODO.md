# TODO — Aarogyam (आरोग्यम)

## High Priority (Next)
- [ ] Sign into Railway and deploy the production `Dockerfile` container (`railway.json`), setting `ADMIN_USERNAME` and `ADMIN_PASSWORD` env vars, then verify the live deployed URL end-to-end.
- [ ] Obtain explicit redistribution/licensing clearance before committing or exporting any third-party pricing/facility datasets publicly.
- [ ] Add GitHub Actions CI running syntax checks, CSP hygiene checks, `validate_i18n.mjs`, and `pytest` (using `fixtures/synthetic/`).

## Completed in v0.7.0
- [x] Smart Budget Planner (`app/optimizer.py`, `POST /api/optimize`) with constrained multi-criteria scoring, budget remaining/shortfall intervals, distance/preference constraints, package+room guard, and `"Add to Journey"`.
- [x] Personalized Healthcare Journey (`My Plan`): chronological vertical timeline, editable notes & `Appointment` phase, 7-day reminders strip, target cap tracker, and printable `@media print` summary.
- [x] Rule-based government scheme matcher (`app/schemes_engine.py`, `POST /api/schemes/match`) with household/age/state/care/cover screening and step-by-step official desk application guidance.
- [x] Zero-retention Medical Bill Analyzer (`app/bill_analyzer.py`, `/api/bills/samples`, `/api/bills/analyze`) with 3 `[SYNTHETIC]` samples, PII redaction, optional local Tesseract OCR, duplicate/math/generic/benchmark flags, and neutral phrasing.
- [x] Optimized hero illustration (`1.89 MB` PNG → **`64.9 KB` WebP** via `<picture>`), `608 / 608` EN/HI keys (`100.0%`), `Dockerfile`, `.dockerignore`, `railway.json`, updated `render.yaml`, and deliverable docs (`docs/EVALUATION_REPORT.md`, `docs/DATASET_COVERAGE.md`, `docs/PRESENTATION_AND_DEMO.md`).

## Completed in v0.6.0
- [x] Automatic DB initialization with clearly labelled `fixtures/synthetic/` fallback for public clones, CI, and Render deployments (`data_mode: "synthetic_demo"`).
- [x] Expanded verified MP records to **91 facilities, 20 doctors, 23 geocoded (11 districts), 76 price records, 55/55 districts** (added 8 GMCs, 11 doctors, Jabalpur & Ujjain CBC listings).
- [x] Offline CSP-safe interactive SVG coordinate map, service & budget (`₹`) filters, itemized `Category`/`Min`/`Max` estimate table, and plain-language comparison recommendation banner.
- [x] Multi-turn contextual memory for `"in dono mein sasta kaun hai"`, `"iska total kharcha"`, `"mere paas wala batao"`, and budget caps; verified with `benchmark_150.py` (`153/160`, `12/12` context, `0` leaks).

## Language & Review
- [ ] Commission qualified human clinical/linguistic review of Hindi (`hi`) medical and scheme wording before live deployment.

## Data & Coverage Expansion
- [ ] Verify facility-level coordinates for the 67 address-only MP hospitals (4 Bhopal: `H09`, `H10`, `H12`, `H13` + 63 district facilities) and resolve `BPL-1MG-PA` conflicting snapshot.
- [ ] Expand verified published hospital tariffs and diagnostic listings beyond Bhopal, Indore, and Gwalior into the remaining 52 MP districts.
- [ ] Add automated `source_date` expiry warnings in `/api/admin/audit`.
