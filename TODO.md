# TODO — Aarogyam (आरोग्यम)

## High Priority (Next)
- [ ] Run real browser visual & interaction QA at `360px`, `768px`, `1024px`, and `1366px` widths (Chrome remote debugging or Playwright), verifying Hindi Devanagari wrapping, RTL alignment (`ur`, `ks`, `sd`), and full keyboard Tab navigation.
- [ ] Compress `static/aarogyam-hero.png` (`1.89 MB`) to optimized WebP/PNG (~150–250 KB) for faster low-bandwidth Tier 2/3 mobile loading while keeping crisp visual quality.
- [ ] Obtain explicit redistribution/licensing clearance before committing or exporting any third-party pricing/facility datasets publicly; add a synthetic sample dataset generator if public CI tests should run without local `data/*.json`.
- [ ] Add GitHub Actions CI running syntax checks, CSP hygiene checks, and pytest (using synthetic fixture JSON when private `data/*.json` is absent).

## Multilingual Expansion
- [x] Full 23-language UI/dictionary localization (`en` + 22 Eighth Schedule languages, 459 keys each, RTL for `ur`/`ks`/`sd`, `localStorage` locale-code persistence, automated `validate_i18n.mjs` check).
- [ ] Commission human linguistic and clinical review for all 22 Indian-language translations (especially concise regional scheme summaries and medical terminology) before live deployment.
- [ ] Localize remaining backend-generated secondary EN/HI-only prose (`questions_to_ask`, `scope_note`, `warnings`, `ranker` criterion detail notes) into all 21 additional scheduled languages.
- [ ] Expand regional-script search aliases and TF-IDF retrieval training examples beyond EN/HI/Hinglish (with honest untouched held-out benchmark tracking).

## Data & Coverage Expansion
- [ ] Verify missing coordinates for 4 Bhopal facilities (`H09`, `H10`, `H12`, `H13`) and resolve `BPL-1MG-PA` conflicting snapshot.
- [ ] Onboard versioned, source-dated, provider-verified tariffs for additional Tier 2 / Tier 3 cities (e.g., Indore, Jabalpur, Jaipur, Lucknow, Nagpur).
- [ ] Add automated `source_date` expiry warnings in `/api/admin/audit`.
