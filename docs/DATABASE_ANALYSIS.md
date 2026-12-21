# Database Analysis

## Current Database: SQLite (`app/db.py`)

- **Path resolution:** `SQLITE_DB_PATH` → `data/catalog.sqlite3` → `/tmp/aarogyam/catalog.sqlite3`.
- **Mode:** Seeded transactionally at startup, opened strictly **read-only** (`?mode=ro`).
- **Active Local Data Mode:** `synthetic_demo` (10 facilities, 1 doctor, 29 prices, 1 scheme, 2 districts) because `data/*.json` are gitignored and absent locally.
- **Tables:**
  1. `facility` (`hospital_id`, `hospital_name`, `category`, `district`, `city`, `division`, `address`, `locality`, `latitude`, `longitude`, `coordinate_status`, `verification_status`, `map_search`, `payload`)
  2. `doctor` (`doctor_id`, `hospital_id`, `display_name`, `specialty`, `source_url`)
  3. `price` (`procedure_id`, `service_key`, `procedure_name`, `category`, `hospital_id`, `pricing_type`, `use_scope`, `unit`, `location`, `district`, `room_category`, `minimum_cost`, `typical_cost`, `maximum_cost`, `source_url`, `source_date`, `verification_status`, `reuse_status`, `payload`)
  4. `scheme` (`scheme_id`, `family`, `discover_all`, `payload`)
  5. `card` (`card_id`, `locale`, `intent`, `approved_text`, `source_url`, `target_id`)
  6. `metadata` (`key`, `value`)

## Gaps Identified

1. No PostgreSQL schema or migration script for production scaling.
2. No `source_documents` or `document_extractions` provenance tables linking prices/facts back to PDF hashes, page numbers, and verification status.
3. No `diagnostic_centres`, `medical_procedures`, `room_categories`, `hospital_locations`, `hospital_departments`, or `hospital_services` normalized tables.
4. No vector database layer (`ChromaDB`) for unstructured documents, brochures, clinical guidelines, and policy PDFs.

## Planned Dual-Store Architecture

| Store | Purpose | Technology |
| --- | --- | --- |
| **Structured Catalog** | Exact hospital profiles, locations, departments, doctors, procedures, prices, room categories, schemes, source provenance | SQLite (local zero-infra POC, read-only runtime) + PostgreSQL schema (`migrations/001_postgres_schema.sql`) |
| **Unstructured Vector Store** | Semantic search over validated & chunked hospital brochures, government schemes, clinical guidelines, diagnostic catalogs, insurance policies | **ChromaDB Persistent** (`data/chromadb/`) with 7 collections |
| **Provenance & Raw Files** | Immutable source files, SHA-256 hashes, extraction text, tables, quality scores, licenses | Filesystem (`Scraper/raw_data/` → `data/final/` → `data/processed/`) |

**Golden Rule:** Pricing calculations and exact tariff lookups always query the structured DB (`facility`, `price`), **never** guessed by the LLM.
