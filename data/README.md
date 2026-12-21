# Datasets Directory

## Published in this repository

- `HOSPITALS.json`, `MEDICAL_COSTS.json`, `HEALTH_SCHEMES.json` — catalogue sources.
- `final/` — approved documents (metadata + extracted text) used by the RAG search.

These are committed so a fresh clone or a hosted deployment answers with the real catalogue instead of the synthetic demo fixtures.

**Licensing note:** records in `MEDICAL_COSTS.json` carry `"reuse_status": "permission_not_confirmed"`, and no blanket open-data redistribution licence has been verified across all third-party sources (CGHS, PM-JAY, hospital web pages, booking directories, map coordinates). Prices are informational, dated, and must be verified with the provider.

## Generated on startup (not committed)

- `catalog.sqlite3` — `app/db.py` validates the JSON (duplicate IDs, invalid ranges, unsafe URLs), seeds it transactionally, and opens it read-only.
- `chromadb/` — the vector index; built automatically from `final/` and the catalogue when empty.
- `rag/`, `processed/` — local embedding model and intermediate pipeline output.

If the three JSON files are missing, the app falls back to clearly labelled synthetic fixtures in `fixtures/synthetic/`.
