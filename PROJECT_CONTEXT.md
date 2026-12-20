# Project Context — Aarogyam (आरोग्यम)

## Mission & Scope
- **Goal:** Independent Indian public-information healthcare navigator aimed at India-wide scheme discovery with focus on Tier 2 and Tier 3 cities.
- **Current Verified Data Scope:** Bhopal, Madhya Pradesh only (unsupported cities display an honest coverage notice and official NHA, ABDM, and ERSS `112` referral links — zero invented local data).
- **Non-Affiliation:** Independent prototype. No government emblem, endorsement, diagnosis, prescription, test selection, binding quote, or live appointment availability claims.

## Architecture (Single Origin)
- **Backend:** Python + FastAPI + Pydantic + SQLite (validated and seeded transactionally from local JSON at startup, then opened strictly read-only URI mode) + scikit-learn (`TfidfVectorizer` char n-gram `2–5`, `sublinear_tf=True`).
- **Frontend:** Vanilla HTML/CSS/ES modules (`static/index.html`, `static/styles.css`, `static/i18n.js`, `static/locales/*.js` for 23 languages, `static/app.js`, `static/aarogyam-hero.png`). Zero JS build step, zero external translation APIs or CDN fonts, strict CSP (`default-src 'self'; script-src 'self'; style-src 'self'`).
- **Localization (`static/i18n.js` + `static/locales/*.js`):** 459 canonical keys across `en` + all 22 Eighth Schedule languages (`ur`, `sd`, `ks` RTL), lazy ES module `import()`, `localStorage` saves locale code only (`aarogyam_lang`), validated with `node validate_i18n.mjs`. Hospital proper names, street addresses, doctor names, official PDF codes, URLs, and numeric ₹ figures remain verbatim for medical accuracy. Concise regional scheme summaries and secondary backend-generated EN/HI strings (`scope_note`, `questions_to_ask`, raw ranker criterion notes) await human clinical/linguistic review.
- **Protected Admin View:** Standalone `static/admin.html` + `static/admin.js` (not linked from patient UI). Requires `ADMIN_USERNAME` and `ADMIN_PASSWORD` env vars (fail-closed `503` when unset, `401` when invalid). Zero patient logs or queries stored.

## Key Safeguards
- **Cost Estimator (`app/estimator.py`):** Whitelists `city_scenario` and `provider_scenario` only; keeps `listing_only`, `audit_only`, and `reference_only` out of numeric totals; separates city ranges from hospital tariffs; blocks package+room double-counting, overlapping rooms, duplicates, multi-clinician summing, conflicting promo snapshots, and out-of-city records.
- **Ranking (`app/ranker.py`):** Separates confirmed service pricing from unconfirmed "Ask First" facilities; disables ranking criteria lacking comparable data across candidates; never assigns `0 km` to null coordinates or counts unknown costs as zero.
- **Assistant (`app/retrieval.py`):** Priority order: (0) apparent ID/PII block without echo → (1) emergency `112` interruption → (2) vision/clinical diagnosis/prescription/test-selection refusal → (3) PA vs AP X-ray clarification → (4) bilingual TF-IDF retrieval over approved templates with provisional cutoffs (`0.30` sim, `0.08` lead).
- **Schemes (`static/app.js` + `/api/schemes`):** Evaluates `discover_all` triples client-side with AND semantics (`unknown` → Verify officially). Groups overlapping PM-JAY family routes and warns against double-counting base ₹5,00,000 cover.
- **Privacy:** Consent-gated RAM-only session care plan (clears on refresh/reset). Generic `.ics` export omits service/identity/symptom details. API responses send `Cache-Control: no-store`.

## Redistribution & Publishing Policy
- Raw JSON datasets (`data/*.json`), seeded SQLite DB (`data/*.sqlite3`), and `research_data/` are excluded via `.gitignore` because `MEDICAL_COSTS.json` marks all 67 records as `reuse_status: "permission_not_confirmed"` and blanket redistribution rights are not verified across third-party sources.
- Never commit `.env` files, API keys, credentials, or personal health data.
