# Changelog

All notable changes to Aarogyam (आरोग्यम) are documented in this file.

## [0.7.0] — 2026-12-20
### Added
- **Smart Budget Planner (`app/optimizer.py`, `POST /api/optimize`):** Constrained multi-criteria optimizer using verified cost fit (`0.40`), evidence strength (`0.25`), browser Haversine distance (`0.20`), and facility preference (`0.15`), with dynamic weight redistribution, strict district scoping, package+room double-counting block, remaining/shortfall intervals, comparable unpriced alternatives, additional-expense prompts, non-deducted scheme routes, explainable reasons, and `"Add to Journey"` button.
- **Personalized Healthcare Journey (`My Plan`):** Chronological vertical timeline with milestone status dots (`Overdue`, `Today`, `Upcoming`, `Done`), `Appointment` category, editable note field, 7-day/overdue reminders strip, optional target budget cap tracking, category spend summary, `.ics` export, **zero-dependency in-memory downloadable PDF report** (`app/pdf_report.py`, `POST /api/plan/report.pdf`), and CSP-safe `@media print` printable summary.
- **Rule-Based Government Scheme Matching (`app/schemes_engine.py`, `POST /api/schemes/match`):** Evaluates real scheme rules plus residence state, age, household category, care need, and existing cover, returning rule-by-rule `possible_match` / `verify_officially` / `unlikely_by_rule` / `outside_scope` status, exclusions, step-by-step official desk application guidance, and zero auto-deduction.
- **Zero-Retention Medical Bill Check (`app/bill_analyzer.py`, `GET /api/bills/samples`, `GET /api/bills/samples/{id}.png`, `POST /api/bills/analyze`):** Strictly in-memory parser supporting 3 clearly labelled `[SYNTHETIC]` sample bills (text + PNG), `.txt`/`.csv`/pasted lines, and optional local `pytesseract` + `Pillow` image OCR (gracefully reporting host OCR binary availability; never retaining files or calling external APIs). Flags possible duplicates, arithmetic inconsistencies, generic labels, and same-district published benchmark gaps with neutral phrasing and automatic PII redaction.
- **Production Deployment & Deliverables:** Added `Dockerfile` (`python:3.12-slim` + `tesseract-ocr-eng` + `tesseract-ocr-hin`, non-root user, `/health` check), `.dockerignore`, `railway.json`, updated `render.yaml`, safe global 500 error handler, Mermaid architecture diagram in `README.md`, [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md), [docs/DATASET_COVERAGE.md](docs/DATASET_COVERAGE.md), and [docs/PRESENTATION_AND_DEMO.md](docs/PRESENTATION_AND_DEMO.md) (90-second demo script + 8-slide deck + limitations).

### Improved
- **Asset Performance & Accessibility:** Resized and converted `static/aarogyam-hero.png` (`1.89 MB` → `868 KB` optimized PNG + **`64.9 KB` WebP** via `<picture>`, **29× smaller** LCP asset with explicit width/height and `fetchpriority="high"`).
- **Localization:** Expanded English & Hindi dictionaries from `496` → **`609` canonical keys** (`node validate_i18n.mjs`: `2/2`, `0` missing, `0` empty, `0` `sameAsEn`, `100.0%`).

## [0.6.0] — 2026-12-20
### Added
- **Automatic DB init & public synthetic fixtures:** Added clearly labelled `fixtures/synthetic/` (`data_mode: "synthetic_demo"`) so fresh clones/CI/Render start cleanly when restricted `data/*.json` files are absent, surfacing a visible warning banner in synthetic mode.
- **Expanded verified MP records (Round 2):** Added 8 verified MP Government Medical Colleges (`BMC Sagar`, `ABVGMC Vidisha`, `GMC Ratlam`, `GMC Khandwa`, `SRVS GMC Shivpuri`, `GMC Datia`, `GMC Chhindwara`, `GMC Satna`), 11 verified doctors (`Shalby Jabalpur`, `BIMR Gwalior`, `Choithram Indore`, `Bombay Hospital Indore`), 7 verified coordinates (`23` total across 11 districts), and 2 verified Dr Lal PathLabs CBC listings (`Jabalpur`, `Ujjain`, code `Z021`, `₹200`). Totals: **91 facilities, 20 doctors, 23 geocoded, 76 prices, 55 / 55 MP districts**.
- **Interactive offline MP map & filters:** Added CSP-safe SVG coordinate map projecting verified facilities + GPS user pin with clickable/keyboard-focusable pins highlighting matching cards, plus **Facility/Service** and **Max published fee (₹)** budget filters.
- **Cost Estimator & Comparison polish:** Added **Category**, **Min**, and **Max** columns to itemized estimates and plain-language **recommendation banner** above side-by-side comparisons (never declaring an unpriced hospital cheaper).
- **Multi-turn assistant memory:** Added `previous_budget_inr` / `budget_cap_inr`, `extract_budget_inr()`, and contextual handlers for `"in dono mein sasta kaun hai"`, `"iska total kharcha"`, and `"mere paas wala batao"` (sorting by Haversine GPS distance when available, clarifying honestly when absent).
- Added `benchmark_150.py` (160 genuinely new unseen queries disjoint from earlier benchmarks).

### Fixed
- Fixed district-source URL leak on non-Bhopal queries (`31cce8d`) and displayed provider names on Hindi assistant listing cards.
- Fixed short Hindi word `"wahan"` fuzzy-matching `"waidhan"` (Singrauli) and prevented MP district name tokens (`Datia`, `Khandwa`, etc.) from triggering false multi-hospital comparisons in `resolve_hospitals()`.

### Verified
- `benchmark_150.py`: **153 / 160 (95.6%)** — intent **123 / 130 (94.6%)** vs keyword baseline **58 / 130 (44.6%)**; safety **12 / 12**, ambiguity **6 / 6**, context **12 / 12**, cross-district leaks **0 / 8**.
- `benchmark_100.py`: **108 / 112 (96.4%)** (no regression); `evaluate_retrieval.py`: **11 / 12 (91.7%)**, **0.971** macro-F1, **6 / 6** safety.
- `pytest -v`: **12 passed** (`14.38s`); `node validate_i18n.mjs`: **2 / 2** (`en`, `hi`), **496 / 496** keys, `100.0%`.
- Live browser QA (`http://127.0.0.1:8000`): verified `verified_local` mode (no synthetic banner), offline SVG MP map with **23 pinned facilities** and pin→card highlight, budget filter (`₹500` → 3 matching facilities + Clear restore), itemized Cost Estimator (`Category`/`Min`/`Max`, duplicate ECG blocked), Compare plain-language recommendation (never calling unpriced facility cheapest), 4-turn contextual Assistant memory, Hindi Indore CBC cards displaying provider names and Indore-only source links, zero horizontal overflow across `360`/`768`/`1024`/`1366` px, and zero console/network errors.

## [0.5.0] — 2026-12-20
### Changed
- **Language Optimization:** Removed the 21 additional Eighth Schedule locale files to focus on complete, clean **English (`en`) and Hindi (`hi`)** localization (475 canonical keys each, `localStorage` persistence of `aarogyam_lang`, live EN↔HI assistant re-translation, zero mixed-language chrome, Hinglish query support).
- **Madhya Pradesh 55-District Expansion:** Added public administrative registry `app/mp_districts.py` covering all **55 official MP districts** across 10 divisions (incl. Maihar, Mauganj, Pandhurna) and expanded local gitignored datasets to **83 verified facilities** (16 with verified approximate coordinates, 67 address-only) and **74 price records** (strictly district-scoped: Bhopal + select Indore & Gwalior verified entries; zero cross-district price leakage).
- **Hybrid NLP Assistant Intelligence (`app/retrieval.py` + `app/cards.py`):** Added `rapidfuzz>=3.9.0` spelling correction, Roman-Hindi/Hinglish normalization, char-level TF-IDF + word-level **LSA (`TruncatedSVD`)** semantic similarity, 55-district fuzzy entity extraction (with Hindi `"agar"` guard), hospital name/ID matching, cheapest-query safety guard, proximity sorting when GPS coordinates are provided, and multi-turn `context` for follow-up questions (`"इन दोनों अस्पतालों में कौन सा सस्ता है?"`).
- **APIs & UI:** Added `GET /api/districts`, district/city/locality/category/specialty/distance-sort filters in Hospitals, active-district scoping in Dashboard & Cost Estimator (gating only unpriced districts without hiding the 55-district directory), and assistant context bar + understood-terms correction chips.

### Fixed
- Fixed cross-district leak in `clarify_service` (`XR_CHEST_AMBIGUOUS`) where non-Bhopal ambiguous X-ray queries returned Bhopal procedure IDs; added `x-ray pa`/`xray pa`/`x-ray ap`/`xray ap` aliases.
- Scoped `compare_hospitals` `city_context` strictly to compared facility districts so Bhopal ranges never appear alongside non-Bhopal hospitals.

### Added
- Added `benchmark_100.py` (112 diverse unseen EN/HI/Hinglish/multi-typo/district/safety/ambiguity/context queries + cross-district leak checks).

### Verified
- `benchmark_100.py`: **108 / 112 (96.4%)** overall — intent **90 / 94 (95.7%)** vs keyword baseline **31 / 94 (33.0%)**; safety **10 / 10**, ambiguity **4 / 4**, context **4 / 4**, cross-district leaks **0**.
- Original 12-query held-out benchmark (`evaluate_retrieval.py`): **11 / 12 (91.7%)**, **0.971** macro-F1, **6 / 6** safety (up from **66.7%** baseline).
- `node validate_i18n.mjs`: **2 / 2** locales (`en`, `hi`), **475 / 475** keys, **0** missing/empty/sameAsEn.

## [0.4.0] — 2026-12-20
### Added
- Implemented complete application-wide multilingual localization for **English + all 22 Eighth Schedule Indian languages** (23 total) under `static/locales/*.js` (459 canonical keys each: `ui`, `cats`, `units`, `services`, `specialties`, `facilities`, `badges`, `reasons`, `schemes`, `guide`).
- Added `validate_i18n.mjs` automated key-coverage, empty-value, and `sameAsEn` validator.
- Rewrote `static/i18n.js` into a lazy dynamic ES module loader with in-memory caching, `localStorage` persistence of the locale code only (`aarogyam_lang`), expanded multi-script search aliases, and dot-path lookup helpers (`t`, `tCat`, `tUnit`, `tService`, `tSpecialty`, `tFacility`, `tBadge`, `tReason`, `tScheme`, `tGuide`).
- Updated `static/index.html` and `static/app.js` to replace hardcoded patient UI strings with centralized keys, pure English labels in English mode (`Scheme Portal`, `Cost Estimator`, `Compare`, `Hospitals`), instant zero-reload language switching preserving active selections/state/results, and localized assistant/estimate/compare/scheme/plan rendering.
- Removed `#fallback-banner` after achieving 100.0% key coverage across all 23 locales; kept concise translated medical-review disclaimer (`footer_review`) in the footer.
- Added CSP-safe per-script regional font stacks, shaping-safe line heights/letter-spacing (`html:not([lang="en"])`), RTL logical padding/mirroring (`ur`, `sd`, `ks`), and wrapping fixes (`overflow-wrap`, `.tag`, mobile buttons) in `static/styles.css`.

### Fixed
- Fixed cross-script leakage in `static/locales/or.js` (Bengali digits `১৮` → Odia `୧୮`) and `static/locales/sat.js` (Bengali `যোগ্য` → Ol Chiki `ᱡᱚᱜᱽᱭᱚᱛᱟ`).

### Verified
- `node validate_i18n.mjs`: 23/23 languages, 459/459 keys, 0 missing, 0 empty, 0 unexpected `sameAsEn` (`100.0%` coverage).
- Cross-script Unicode purity audit: 0 issues; HTML/JS key audit: 0 missing; CSP audit: 0 inline `style=`/`on*=`; ESM syntax check: 26/26 files, 0 errors.
- Live HTTP asset check: 27/27 returned `200`; runtime Node test against live API enums: 0 issues across all 23 locales (RTL verified for `ur`/`sd`/`ks`, `localStorage` holds only `aarogyam_lang`).
- `pytest -v`: `9 passed` (`7.59s`), including serving all 23 `/static/locales/*.js` files and verifying `#fallback-banner` removal.
- *Limitation:* Live rendered visual/overflow QA in headless/remote Chrome was not executed in this environment (`DevToolsActivePort` and Playwright unavailable); human linguistic & clinical review of regional medical/scheme wording remains required before live deployment.

## [0.3.0] — 2026-12-20
### Added
- Redesigned patient frontend as **Aarogyam (आरोग्यम)** matching the `Aarogyam.html` visual reference (white masthead, `#103954` navy nav, `#e1f3ed` mint hero with supplied illustration `static/aarogyam-hero.png`, `#006d61` teal actions).
- Added accessible font-size controls (`A−`/`A`/`A+` via CSP-safe classes), high-contrast toggle (`◐`), skip link, and logical RTL CSS support (`[dir="rtl"]`).
- Added `static/i18n.js` with English + all **22 Eighth Schedule languages** (23 total), RTL for Urdu (`ur`), Kashmiri (`ks`), and Sindhi (`sd`), regional-script & Hinglish search aliases, and visible English fallback banner requiring human review before claiming full medical translation.
- Added city scope selector defaulting to Bhopal (`MP`); unsupported Tier 2 / Tier 3 cities display a coverage notice and official NHA/ABDM/112 referral links without inventing local data.
- Separated national schemes and Madhya Pradesh state routes inside **Yojana Portal**, added searchable service list + room/days controls in **Kharch Anuman**, aligned multi-column table in **Tulna**, and full doctor/locality/specialty/service search in **Aspataal**.
- Aligned standalone protected admin console (`/static/admin.html`) to Aarogyam styling, unlinked from patient UI.

### Verified
- `pytest -v`: `9 passed` (`7.17s`), covering routes, fixtures, scope guards, ranking flips, safety/PII checks, schemes, fail-closed admin auth, CSP headers, and new static assets.
- ES module syntax checks passed for `static/i18n.js`, `static/app.js`, and `static/admin.js`.
- Verified zero inline `style=` or `on*=` attributes and live CSP compliance.

## [0.2.0] — 2026-12-20
### Changed
- First UI redesign separating the protected read-only admin audit console to `/static/admin.html`.
- Removed demo presets, raw record counts, internal IDs, and algorithm jargon from patient-facing views.
- Replaced inline budget progress width style with CSP-safe native `<progress>`.

## [0.1.0] — 2026-12-20
### Added
- FastAPI + SQLite read-only catalogue backend (`app/db.py`, `app/main.py`) with strict JSON validation, rate limiting, security headers, and fail-closed HTTP Basic Auth audit route.
- Scope-filtered interval arithmetic cost estimator (`app/estimator.py`) enforcing `use_scope` whitelist, scenario separation, package+room blocking, overlapping room blocking, duplicate blocking, H14 multi-clinician separation, and out-of-city rejection.
- Explainable weighted hospital comparison engine (`app/ranker.py`) grouping Confirmed Evidence vs Ask Provider First and disabling missing criteria (never assigning `0 km` to null coordinates).
- Bilingual EN/HI/Hinglish TF-IDF retriever (`app/retrieval.py`, `app/cards.py`) using `TfidfVectorizer(analyzer='char_wb', ngram_range=(2,5), sublinear_tf=True)`, emergency `112` pre-filter, clinical refusal, PII blocking without echo, and PA vs AP X-ray view distinction.
- Held-out evaluation script (`evaluate_retrieval.py`): TF-IDF **8/12 (66.7%)** correct, **0.705** macro-F1 vs exact keyword baseline **2/12 (16.7%)**; safety/emergency/PII **6/6 (100%)**, **0 misses**.
- Pytest verification suite (`tests/test_app.py`) and Render deployment config (`render.yaml`).
