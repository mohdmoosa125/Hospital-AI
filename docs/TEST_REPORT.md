# Local verification

Windows, Python 3.12, Edge via Playwright, local Tesseract and the public SQLite fixture.

* pytest — 21 passed, 9 skipped. One Starlette TestClient deprecation warning for httpx. Initial mixed run failed 12 private-catalog assumptions. Added public assertions for counts, guide citations and admin behavior. Nine original tests remain conditional on the verified catalog. See tests/test_poc.py for synthetic coverage.
* Verified emergency precedence, absent district, Hindi and English knee navigation, no Gwalior price, strict district rejection, quantity validation, three rankings, ₹950 estimate, consent, invalid and oversized uploads, PDF text and real OCR. Model tests use mocked timeout, 429, acceptable index and invalid content.
* node validate_i18n.mjs — 632 keys per language, no empty or missing strings.
* qa/journey.py — 1366 px English and 390 px Hindi passed. Assistant to hospital filter, three-line estimator, comparison, consented appointment with actual expense, report upload and clear.
* Baseline port 8132 and revised port 8133 — 30 screenshots each across 1366, 768 and 390 px. No document-wide overflow detected. Reviewed contact sheets. The bill panel gained a collapsed report form. Comparison and provider entries reflect new fixtures. No change to navigation, logo or stylesheet.
* No claim of exhaustive control, accessibility, load, production security, real model or private data testing. See KNOWN_LIMITATIONS.md.

## Conversational voice update

21 tests passed and nine private-catalog tests skipped after expanding to ten facilities. Locale validation passed for all 639 keys in each language. Headless Edge exercised two turns through the real guide with simulated recognition and playback, cancellation, Hindi locale selection and microphone error recovery. Physical microphone capture and voice quality were not tested.
