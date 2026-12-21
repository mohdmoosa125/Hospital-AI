# Data Pipeline Plan — Raw → Validated → Final → RAG

## Directory Separation

```text
Aarogyam/
├── Scraper/                  # Completely isolated acquisition & validation code
│   ├── config/               # sources.yaml, categories.yaml, scraper_config.yaml
│   ├── sources/              # government, hospital, diagnostic, guideline, insurance
│   ├── scrapers/             # pdf, website, api, sitemap
│   ├── downloader/           # download_manager, retry_manager, file_verification
│   ├── raw_data/             # Unvalidated immutable downloads (gitignored)
│   ├── validation/           # pdf_validator, source_validator, duplicate_detector, quality_scorer, validation_pipeline
│   ├── cleaning/             # text_cleaner, regex_patterns, entity_extractor, normalization
│   ├── rejected/             # Failed validation (gitignored, never indexed)
│   ├── quarantine/           # Borderline / OCR-pending / low-provenance (gitignored)
│   ├── reports/              # Quality & ingestion JSON/MD reports
│   ├── logs/                 # Structured logs (gitignored)
│   ├── tests/                # Unit tests for regex, validation, dedup, scoring
│   └── main.py               # CLI entry point (crawl / validate / promote / report)
│
└── data/
    ├── final/                # ONLY approved validated documents & outputs
    │   ├── hospitals/
    │   ├── government/
    │   ├── medical_guidelines/
    │   ├── diagnostics/
    │   ├── insurance/
    │   ├── extracted_text/
    │   ├── tables/
    │   └── metadata/
    ├── processed/            # Structure-aware chunks & embedding metadata
    │   ├── chunks/
    │   ├── embeddings_metadata/
    │   └── processing_reports/
    ├── chromadb/             # Persistent vector DB (gitignored)
    └── quarantine/           # App-level quarantine
```

## Validation & Quality Gates

Every downloaded or ingested file passes in strict sequence:
1. **Source validation:** Official/authorized domain check, license/permission metadata, download timestamp, URL provenance.
2. **File/PDF integrity validation:** Magic bytes (`%PDF-`), readable page tree, page count, encryption check, non-empty check, corruption rejection.
3. **Duplicate detection:** Exact SHA-256 hash + normalized content MinHash/simhash similarity check.
4. **Text extraction / OCR routing:** Native text via `pypdfium2` first; OCR via `pytesseract` only when native text density falls below threshold (quarantined if OCR binary unavailable).
5. **Cleaning & entity extraction:** Reusable regex extractors (hospital names, specialties, phone, email, URL, PIN codes, INR amounts, dates, tests, procedures, room classes, doc IDs, headings) preserving original text provenance.
6. **Quality scoring (0–100 configurable threshold):**
   - `>= 65` + valid provenance + non-duplicate → **APPROVED** → copied to `data/final/<category>/` + provenance JSON + extracted text.
   - `40–64` or OCR-pending → **QUARANTINED** → `Scraper/quarantine/` (not indexed).
   - `< 40`, corrupt, empty, duplicate, or invalid source → **REJECTED** → `Scraper/rejected/` (never indexed).

## Compliance & Polite Scraping Rules

- Respect `robots.txt` (`urllib.robotparser`), configurable rate limits (`>= 1.5s` delay), realistic User-Agent identifying the independent research prototype.
- Never bypass CAPTCHAs, logins, paywalls, or anti-bot gates.
- Never collect patient portals or PII.
- Keep all source URLs, licenses, organizations, and SHA-256 hashes immutable in provenance records.
- Target **~10 GB progressively** via configurable source batches (`sources.yaml`), starting with a representative verified POC sample.
