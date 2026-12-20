# Synthetic Test & Public-Clone Fixtures

**100% SYNTHETIC DATA — NOT REAL HOSPITALS, DOCTORS, OR MEDICAL PRICES.**

These fixtures exist solely so fresh public clones of `Aarogyam`, CI tests, and
deployments without restricted local `data/*.json` files can initialize SQLite
automatically and run safely (`data_mode: "synthetic_demo"`).

Do **not** use these numbers for patient care or real healthcare budgeting.
To run with verified local records, place `HOSPITALS.json`, `MEDICAL_COSTS.json`,
and `HEALTH_SCHEMES.json` inside `data/` (gitignored).
