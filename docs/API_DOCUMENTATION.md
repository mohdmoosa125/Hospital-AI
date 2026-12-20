# Single-origin API

See /docs on the running server for the FastAPI schemas. Use JSON for the examples below.

| Method and path | Input or purpose |
| --- | --- |
| GET /health | Check ready, data_mode and dataset_counts |
| GET /api/catalog | Facilities, doctor listings, specialties, services and prices |
| GET /api/districts | District coverage |
| POST /api/guide | `{"query":"knee pain in Bhopal","locale":"en"}` |
| POST /api/estimate | `{"lines":[{"procedure_id":"SYN-BPL-01-OPD","qty":1}]}` |
| POST /api/compare | `{"hospital_ids":["SYN-BPL-01","SYN-BPL-02","SYN-BPL-03"],"service_key":"OPD","budget_cap_inr":420}` |
| POST /api/optimize | Budget, district and service key |
| POST /api/plan/report.pdf | Generate a plan PDF from items |
| POST /api/medical-documents/summarize?locale=en | Raw application/pdf body with X-Sample-Consent set to yes. Returns title, mode and rows with page, term, value and meaning |
| GET /api/admin/audit | Basic authentication, disabled without server credentials |

Sample endpoint errors include 403 consent, 413 size, 415 type, 422 extraction and 503 missing OCR. No stored files or download IDs. The public upload route is for synthetic samples only. All API routes share a per-process IP limit.
