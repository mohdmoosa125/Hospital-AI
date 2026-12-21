# Scraper — Healthcare Data Acquisition & Validation Pipeline

Isolated, polite, compliance-first data pipeline for **Aarogyam**. Never mixed with frontend or serving RAG logic.

## Pipeline Flow

`Official Sources` → `Scraper/raw_data/` (immutable + SHA-256 + provenance JSON) → `ValidationPipeline` (source check, PDF integrity, dedup, text extraction/OCR, regex cleaning, quality scoring) →
- **APPROVED (`score >= 65`)** → `data/final/<category>/` + `data/final/extracted_text/` + `data/final/metadata/`
- **QUARANTINE (`40..64` or OCR-pending)** → `Scraper/quarantine/` (never indexed)
- **REJECTED (`< 40`, corrupt, duplicate, invalid source)** → `Scraper/rejected/` (never indexed)

## Usage

```powershell
# List configured authorized sources
.\.venv\Scripts\python.exe -m Scraper.main --mode list-sources

# Crawl a polite sample batch (respects robots.txt and rate limits)
.\.venv\Scripts\python.exe -m Scraper.main --mode crawl --category diagnostics --max-sources 2

# Register a local authorized PDF into immutable raw_data/
.\.venv\Scripts\python.exe -m Scraper.main --mode ingest-local --file data/rag/pdfs/delhi-panel.pdf --category government --org "CGHS Public Panel" --url "https://cghs.nic.in/"

# Run validation, dedup, quality scoring & promote approved files to data/final/
.\.venv\Scripts\python.exe -m Scraper.main --mode validate
```
