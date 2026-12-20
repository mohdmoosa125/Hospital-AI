# TODO — Aarogyam (आरोग्यम)

## High Priority (Next)
- [ ] Run real browser visual & interaction QA at `360px`, `768px`, `1024px`, and `1366px` widths (Chrome remote debugging or Playwright), verifying Hindi Devanagari wrapping, RTL alignment (`ur`, `ks`, `sd`), and full keyboard Tab navigation.
- [ ] Compress `static/aarogyam-hero.png` (`1.89 MB`) to optimized WebP/PNG (~150–250 KB) for faster low-bandwidth Tier 2/3 mobile loading while keeping crisp visual quality.
- [ ] Obtain explicit redistribution/licensing clearance before committing or exporting any third-party pricing/facility datasets publicly; add a synthetic sample dataset generator if public CI tests should run without local `data/*.json`.
- [ ] Add GitHub Actions CI running syntax checks, CSP hygiene checks, and pytest (using synthetic fixture JSON when private `data/*.json` is absent).

## Completed in v0.5.0
- [x] Simplified UI localization to clean English (`en`) and Hindi (`hi`) (475 keys each, zero mixed-language chrome, `localStorage` persistence, Hinglish query support).
- [x] Expanded searchable facility coverage across all 55 official Madhya Pradesh districts (`83` facilities, `16` verified geocoded, `74` strictly district-scoped price rows).
- [x] Upgraded assistant to offline hybrid RapidFuzz + char TF-IDF + word LSA semantic similarity with multi-turn follow-up context and `benchmark_100.py` (`108/112` unseen queries, `0` cross-district leaks).

## Language & Review
- [ ] Commission qualified human clinical/linguistic review of Hindi (`hi`) medical and scheme wording before live deployment.

## Data & Coverage Expansion
- [ ] Verify facility-level coordinates for the 67 address-only MP hospitals (4 Bhopal: `H09`, `H10`, `H12`, `H13` + 63 district facilities) and resolve `BPL-1MG-PA` conflicting snapshot.
- [ ] Expand verified published hospital tariffs and diagnostic listings beyond Bhopal, Indore, and Gwalior into the remaining 52 MP districts.
- [ ] Add automated `source_date` expiry warnings in `/api/admin/audit`.
