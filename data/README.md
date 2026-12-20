# Local Datasets Directory

Raw JSON datasets (`HOSPITALS.json`, `MEDICAL_COSTS.json`, `HEALTH_SCHEMES.json`) and the seeded SQLite file (`catalog.sqlite3`) are intentionally **excluded from the public repository** via `.gitignore`.

## Why Excluded

All 67 records in `MEDICAL_COSTS.json` carry `"reuse_status": "permission_not_confirmed"`, and no blanket open-data redistribution licence has been verified across all third-party published sources (CGHS, PM-JAY, hospital web pages, booking directories, and map coordinates).

## Local Setup

Place your authorized local copies in this directory before starting the server:
- `data/HOSPITALS.json`
- `data/MEDICAL_COSTS.json`
- `data/HEALTH_SCHEMES.json`

On startup, `app/db.py` validates schemas, checks for duplicate IDs / invalid ranges / unsafe URLs, seeds `data/catalog.sqlite3` transactionally, and opens it strictly read-only.
