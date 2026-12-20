# Project Context — Aarogyam (आरोग्यम)

## Mission & Scope
- **Goal:** Independent Indian public-information healthcare navigator focused on **all 55 districts of Madhya Pradesh** with national + MP health scheme discovery.
- **Current Verified Data Scope:** **91** verified facilities across all **55** MP districts (**20** verified doctors, **23** verified approximate coordinates, **76** strictly district-scoped price records across Bhopal, Indore, Gwalior, Jabalpur, and Ujjain). Unpriced districts show official `.nic.in` portals — Bhopal prices are never applied to other districts. Public clones without `data/*.json` auto-seed clearly labelled synthetic fixtures (`fixtures/synthetic/`, `data_mode: "synthetic_demo"`).
- **Non-Affiliation:** Independent prototype. No government emblem, endorsement, diagnosis, prescription, test selection, binding quote, or live appointment availability claims.

## Architecture (Single Origin)
- **Backend:** Python + FastAPI + Pydantic + SQLite (validated and seeded transactionally from local JSON at startup, falling back cleanly to `fixtures/synthetic/` on fresh checkouts, then opened strictly read-only URI mode) + RapidFuzz + scikit-learn (`TfidfVectorizer` char n-gram `2–5` + word-level `TruncatedSVD` LSA) + Pillow/pytesseract (optional local zero-retention OCR; binary bundled in `Dockerfile`).
- **New `v0.7.0` Modules:** `app/optimizer.py` (constrained multi-criteria Smart Budget Planner), `app/schemes_engine.py` (rule-based scheme matching with application steps), `app/bill_analyzer.py` (zero-retention in-memory bill consistency & benchmark analyzer).
- **Frontend:** Vanilla HTML/CSS/ES modules (`static/index.html`, `static/styles.css`, `static/i18n.js`, `static/locales/en.js`, `static/locales/hi.js`, `static/app.js`, optimized `static/aarogyam-hero.webp` 64 KB + PNG fallback). Zero JS build step, zero external translation APIs or CDN fonts, strict CSP (`default-src 'self'; script-src 'self'; style-src 'self'`), printable `@media print` Healthcare Journey summary.
- **Localization:** English (`en`) and Hindi (`hi`) only (**608** canonical keys each, `localStorage` saves locale code only as `aarogyam_lang`, validated with `node validate_i18n.mjs`), plus Hinglish query understanding across search and assistant. Hospital proper names, street addresses, doctor names, official PDF codes, URLs, and numeric ₹ figures remain verbatim for medical accuracy.
- **Protected Admin View:** Standalone `static/admin.html` + `static/admin.js` (not linked from patient UI). Requires `ADMIN_USERNAME` and `ADMIN_PASSWORD` env vars (fail-closed `503` when unset, `401` when invalid). Zero patient logs or queries stored.

## Key Safeguards
- **Cost Estimator (`app/estimator.py`):** Whitelists `city_scenario` and `provider_scenario` only; keeps `listing_only`, `audit_only`, and `reference_only` out of numeric totals; separates city ranges from hospital tariffs; blocks package+room double-counting, overlapping rooms, duplicates, multi-clinician summing, conflicting promo snapshots, and out-of-city records.
- **Ranking (`app/ranker.py`):** Separates confirmed service pricing from unconfirmed "Ask First" facilities; disables ranking criteria lacking comparable data across candidates; never assigns `0 km` to null coordinates or counts unknown costs as zero.
- **Assistant (`app/retrieval.py`):** Priority order: (0) apparent ID/PII block without echo → (1) emergency `112` interruption → (2) vision/clinical diagnosis/prescription/test-selection refusal → (3) RapidFuzz + Hinglish normalization → (4) multi-turn context follow-ups & PA vs AP X-ray clarification → (5) hybrid char TF-IDF + word LSA + entity priors over all 55 MP districts with zero cross-district price leakage.
- **Schemes (`static/app.js` + `/api/schemes`):** Evaluates `discover_all` triples client-side with AND semantics (`unknown` → Verify officially). Groups overlapping PM-JAY family routes and warns against double-counting base ₹5,00,000 cover.
- **Privacy:** Consent-gated RAM-only session care plan (clears on refresh/reset). Generic `.ics` export omits service/identity/symptom details. API responses send `Cache-Control: no-store`.

## Redistribution & Publishing Policy
- Raw JSON datasets (`data/*.json`), seeded SQLite DB (`data/*.sqlite3`), and `research_data/` are excluded via `.gitignore` because `MEDICAL_COSTS.json` marks all 67 records as `reuse_status: "permission_not_confirmed"` and blanket redistribution rights are not verified across third-party sources.
- Never commit `.env` files, API keys, credentials, or personal health data.
