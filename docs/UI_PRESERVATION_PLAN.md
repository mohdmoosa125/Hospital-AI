# UI Preservation Plan

## Non-Negotiable Visual Constraints

- **DO NOT redesign the UI.**
- Preserve existing branding (`Aarogyam / आरोग्यम`), palette (`#103954` navy nav, `#e1f3ed` mint hero, `#006d61` teal actions, `#f5f8fa` background), typography (system Latin + Devanagari fonts), header/navigation bar, responsive breakpoints (1366px, 768px, 390px), accessibility controls (`A−/A/A+`, high contrast), and strict CSP (`default-src 'self'`).
- Preserve all 9 existing tabs:
  1. Home
  2. Budget Planner
  3. Scheme Portal
  4. Cost Estimator
  5. Compare
  6. Hospitals
  7. Bill Check
  8. Voice Assistant
  9. My Plan

## Allowed Minimal Additive Integrations

1. **`static/app.js` (`renderGuideResult`)**:
   - Already renders `res.approved_text`, `res.evidence_cards`, `res.source_urls`, `res.mode` badge (`openrouter` vs `report_local`), `res.corrections`, `res.alternatives`, and `res.hospital_cards`.
   - Enhance cleanly to display **RAG citation details** (document title, page number, section, verification badge) inside the existing `.panel` / `.tag` CSS classes when `res.citations` is returned.
   - Ensure `res.mode === "openrouter"` or `"rag_local"` displays cleanly without breaking existing `i18n.js` keys.
2. **`static/locales/en.js` & `static/locales/hi.js`**:
   - Add only minimal matching keys (verified via `node validate_i18n.mjs`) for citation page label / grounded RAG badge if needed.
3. **Zero breaking changes to API contracts**: All existing endpoints (`/health`, `/api/catalog`, `/api/districts`, `/api/estimate`, `/api/compare`, `/api/guide`, `/api/schemes`, `/api/schemes/match`, `/api/optimize`, `/api/bills/*`, `/api/plan/report.pdf`, `/api/medical-documents/summarize`, `/api/admin/*`) keep backward-compatible schemas.
