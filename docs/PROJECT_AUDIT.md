# Project Audit

Public main ships a Python 3.12 FastAPI service, plain JS, CSS and two locales. Baseline runtime FastAPI 0.168.3, Uvicorn 0.58.0 and scikit-learn 1.6.1. Docker installs Tesseract. Render and Railway configs exist. Only admin uses Basic auth via environment. No hosted LLM or patient accounts.

Edge navigation audit at 1366, 768 and 390 px covered Home, Budget Planner, Scheme Portal, Cost Estimator, Compare, Hospitals, Bill Check, Assistant, My Plan and admin login. All patient panels opened without page overflow. Preserve panels, navigation, tokens and animations. Screens under sibling before/. No visual redesign needed.
