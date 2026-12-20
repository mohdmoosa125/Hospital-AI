# Aarogyam — 90-Second Judge Demo Script, 8-Slide Deck & Limitations

## 90-Second Judge Demonstration Script

- **0:00–0:15 — Problem & Portal Identity (`Home`)**  
  *"Patients in Tier-2 and Tier-3 India face opaque hospital pricing, confusing government schemes, and mixed-language search. Aarogyam is an independent, source-backed, bilingual English/Hindi public-service navigator covering all 55 districts of Madhya Pradesh — zero fabricated prices, zero diagnoses."*  
  Show the mint hero (optimized 64 KB WebP), 4 equal primary services, and live EN ↔ HI toggle.

- **0:15–0:35 — Smart Budget Planner (`Budget Planner`)**  
  Enter `₹1,000`, `Bhopal`, `CBC` (or `XR_CHEST_PA`). Click **Find best options**.  
  Point out: budget remaining/shortfall range, explainable multi-criteria fit score (`cost fit + evidence + distance + preference`), separate city benchmark, unpriced comparable alternatives (never treated as ₹0), and **"Add to Journey"**.

- **0:35–0:50 — Personalized Healthcare Journey & Print Summary (`My Plan`)**  
  Show the item landing on the chronological timeline with upcoming 7-day reminder badge, editable planned vs paid expenses, target budget cap progress bar, `.ics` export, and **Print summary**.

- **0:50–1:05 — Rule-Based Schemes & Bill Check (`Scheme Portal` + `Bill Check`)**  
  Select `Age: 72`, `MP`, `BPL/SECC` → transparent rule-by-rule `Possible match` / `Verify officially` status + step-by-step official desk guidance (never auto-deducted).  
  Switch to **Bill Check**, click the `[SYNTHETIC]` Duplicate & Subtotal sample → flags duplicate `CBC`, arithmetic mismatch (`₹1,700` vs `₹1,850`), zero retention, non-accusatory phrasing.

- **1:05–1:25 — Bilingual Hinglish Assistant & Safeguards (`Assistant`)**  
  Type `"indor me cbc tst ka khrcha ktna"` → shows typo normalization, context chip (`Indore`), provider-labelled cards, and Indore-only source URLs. Note `"mere paas wala batao"` handles GPS vs honest clarification. Mention `112` emergency interception & PII blocking.

- **1:25–1:30 — Verification & Impact**  
  *"100% EN/HI coverage (608 keys), 95.6% on 160 unseen queries, 100% safety, zero cross-district leaks, strict CSP, and Docker-ready deployment with auto-seeded synthetic fallback."*

---

## 8-Slide Presentation Content

### Slide 1 — Title: Aarogyam (आरोग्यम)
- Source-backed Healthcare Cost Optimization & Navigation Platform for Madhya Pradesh (55 districts).
- English & Hindi + Hinglish queries · Privacy-first · Zero diagnoses or invented prices.

### Slide 2 — The Problem
- Families compare hospitals blindly across PDFs, lab sites, and word-of-mouth quotes.
- Mixing city ranges, named hospital tariffs, and reimbursement rates causes double-counting and bill shock.
- Scheme eligibility rules (`PM-JAY`, `Niramayam`, `70+`, `JSSK`, `RBSK`) are hard to navigate without overpromising.

### Slide 3 — Our Solution: 5 Integrated Workflows
- **Smart Budget Planner:** Constrained multi-criteria optimization across budget, distance, evidence, and preference.
- **Cost Estimator & Compare:** Scope-isolated interval arithmetic + side-by-side comparison (never ranking missing fees as ₹0).
- **Rule-Based Scheme Portal:** Transparent match status + application steps + official verification links.
- **Healthcare Journey & Bill Check:** Session-only timeline + printable summary + zero-retention bill consistency audit.
- **Hybrid EN/HI/Hinglish Assistant:** RapidFuzz + char TF-IDF + LSA with multi-turn memory.

### Slide 4 — Architecture & Safety Design
- Single-origin FastAPI + SQLite + vanilla ES modules (zero CDN, strict CSP, zero inline JS/CSS).
- Offline SVG MP map (23 verified pinned facilities + browser Haversine GPS).
- Data safeguards: `use_scope` whitelist, package+room overlap blocker, cross-district leak prevention, fail-closed admin HTTP Basic Auth.
- Zero-retention privacy: `My Plan` lives in browser memory; Bill Analyzer processes strictly in RAM with PII redaction.

### Slide 5 — Dataset & Coverage Reality
- **91** verified facilities across **55 / 55** MP districts · **20** doctors · **23** geocoded · **76** price records · **5** schemes.
- Honest transparency: **5** districts carry local published tariffs (`Bhopal`, `Indore`, `Gwalior`, `Jabalpur`, `Ujjain`); **50** are directory-only with official `.nic.in` portals.
- Restricted third-party raw JSON stays gitignored; fresh public checkouts auto-boot on clearly labelled `fixtures/synthetic/`.

### Slide 6 — Verified AI & Quality Benchmarks
- `benchmark_150.py` (160 unseen queries): **153 / 160 (95.6%)**; intent **94.6%** vs keyword baseline **44.6%**.
- `benchmark_100.py` (112 queries): **108 / 112 (96.4%)**; `evaluate_retrieval.py`: **11 / 12 (91.7%)**, macro-F1 **0.971**.
- Safety **100%**, ambiguity **100%**, context **100%**, cross-district leaks **0**.
- Localization: `608 / 608` EN & HI keys (`100.0%`), optimized hero image **64 KB WebP** (29× smaller than original PNG).

### Slide 7 — Known Limitations & Responsible Scope
- Not a diagnostic tool, booking engine, or legal eligibility authority.
- **50 / 55** MP districts lack verified local tariff tables; **68 / 91** facilities are address-only.
- Live image OCR requires host `tesseract-ocr` binary (included in production `Dockerfile`; text/CSV + synthetic samples work anywhere).
- Human clinical & linguistic review of Hindi translations is required before real patient launch.

### Slide 8 — Roadmap & Deployment
- Containerized production `Dockerfile` (`python:3.12-slim` + `tesseract-ocr-eng` + `tesseract-ocr-hin`), `railway.json`, `render.yaml`, `/health` check.
- Next steps: partner with MP hospitals/labs for licensed tariff feeds, expand geocoding, run clinical Hindi review, and add structured PDF bill parsing.

---

## Remaining Limitations (Summary)

1. **Geographic Tariff Depth:** Published tariffs/listings currently cover 5 of 55 MP districts; 50 districts show verified directory entries and `.nic.in` portals only.
2. **Coordinate Completeness:** 68 / 91 facilities lack verified lat/lon coordinates and are excluded from map pins & distance sorting.
3. **Licensing:** Local third-party price snapshots carry `permission_not_confirmed` and are excluded from the public repository (`fixtures/synthetic/` used instead).
4. **OCR Host Dependency:** Image OCR (`pytesseract`) requires system `tesseract-ocr` (installed in `Dockerfile`, absent in default Windows dev shells).
5. **Medical & Language Review:** Automated Hindi coverage is `100.0%`, pending human clinical and linguistic sign-off.
6. **No Live Availability:** Real-time OPD slots, bed counts, and live negotiated quotes remain unknown and must be confirmed directly.
7. **Evaluation Edge Cases:** 7 / 130 unseen intent errors remain in `benchmark_150.py` (listed honestly in `docs/EVALUATION_REPORT.md`).
