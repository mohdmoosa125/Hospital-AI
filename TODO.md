# TODO — Aarogyam (आरोग्यम)

## High Priority (Next)
- [ ] Run real browser visual & interaction QA at `360px`, `768px`, `1024px`, and `1366px` widths (Chrome remote debugging or Playwright), verifying Hindi Devanagari wrapping, RTL alignment (`ur`, `ks`, `sd`), and full keyboard Tab navigation.
- [ ] Compress `static/aarogyam-hero.png` (`1.89 MB`) to optimized WebP/PNG (~150–250 KB) for faster low-bandwidth Tier 2/3 mobile loading while keeping crisp visual quality.
- [ ] Obtain explicit redistribution/licensing clearance before committing or exporting any third-party pricing/facility datasets publicly; add a synthetic sample dataset generator if public CI tests should run without local `data/*.json`.
- [ ] Add GitHub Actions CI running syntax checks, CSP hygiene checks, and pytest (using synthetic fixture JSON when private `data/*.json` is absent).

## Multilingual Expansion
- [ ] Commission human linguistic and clinical review for Hindi (`hi`) official/medical phrasing and full translations beyond navigation labels for the remaining 21 Eighth Schedule languages (`as`, `bn`, `brx`, `doi`, `gu`, `kn`, `ks`, `kok`, `mai`, `ml`, `mni`, `mr`, `ne`, `or`, `pa`, `sa`, `sat`, `sd`, `ta`, `te`, `ur`).
- [ ] Expand regional-script search aliases and TF-IDF bilingual intent examples (with honest untouched held-out benchmark tracking).

## Data & Coverage Expansion
- [ ] Verify missing coordinates for 4 Bhopal facilities (`H09`, `H10`, `H12`, `H13`) and resolve `BPL-1MG-PA` conflicting snapshot.
- [ ] Onboard versioned, source-dated, provider-verified tariffs for additional Tier 2 / Tier 3 cities (e.g., Indore, Jabalpur, Jaipur, Lucknow, Nagpur).
- [ ] Add automated `source_date` expiry warnings in `/api/admin/audit`.
