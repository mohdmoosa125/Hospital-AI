# Aarogyam demo architecture

Edge or another modern browser loads ES modules from the same FastAPI origin. The UI uses static/styles.css, locale dictionaries and the existing panel navigation. No frontend build step. Catalog metadata selects demo-specific wording.

At startup seed_database rebuilds the read-only reference catalog. The original guide runs its privacy, emergency and clinical checks before app/orchestrator.py handles joint navigation. The estimator and comparison routes share catalog records. The browser holds consented plan items and exports calendar reminders and PDFs. Reports use a separate stateless POST backed by PDFium and Tesseract.

A single process is sufficient for a local presentation. Rate limits are process-local. The public demo is unsuitable for real patient data.
