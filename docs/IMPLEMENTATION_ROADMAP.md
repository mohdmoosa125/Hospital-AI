# Implementation Roadmap — Aarogyam Healthcare AI Upgrade

| Phase | Milestone | Deliverable | Target Verification |
| --- | --- | --- | --- |
| 1 | Complete Project Audit | Repository inventory, baseline test run, findings | 21 passed, 10 skipped baseline recorded |
| 2 | Architecture & Docs | 8 audit/architecture markdown docs + progress tracker | All files created in `docs/` |
| 3 | Separate `Scraper/` Module | Configs, sources, scrapers, downloader, validation, cleaning, CLI | Unit tests for regex, validation, dedup, scoring |
| 4 | Representative Data Collection | Authorized healthcare documents + existing `delhi-panel.pdf` | Provenance JSON + SHA-256 hashes logged |
| 5 | Raw Data Validation | PDF integrity, source validation, dedup, quality scoring | Quality report JSON generated |
| 6 | Final Data Separation | Only APPROVED files promoted to `data/final/` | Zero rejected/corrupt files in `data/final/` |
| 7 | Extraction & Cleaning | Native `pypdfium2` + OCR hook + regex + normalization | Unit tests on Indian currency, PIN, phone, dates, tests |
| 8 | Structure-Aware Chunking | Heading/table/page-aware chunks in `data/processed/chunks/` | Chunk metadata completeness checks |
| 9 | Multilingual Embeddings | Pluggable `EmbeddingProvider` (local ONNX MiniLM, BGE-M3/E5 ready, fallback) | Embedding latency & EN/HI/Hinglish benchmark |
| 10 | ChromaDB Service Layer | Persistent 7-collection store, batch/incremental indexing, backup/restore | CRUD, dedup, deletion, stats tests |
| 11 | Hybrid Retrieval & Reranking | Vector + BM25 + metadata filter + RRF + reranker | Retrieval precision/recall/MRR evaluation |
| 12 | OpenRouter Gateway | Retries, backoff, fallback, structured JSON, token/latency metrics, cache | Mocked + live-if-key-present tests |
| 13 | Central Healthcare Orchestrator | Safety → Multilingual → Structured DB → Hybrid RAG → OpenRouter | End-to-end grounded citation tests |
| 14 | Existing UI Integration | Minimal additive citation & mode display in `static/app.js` (no redesign) | `node validate_i18n.mjs` + API contract checks |
| 15 | Evaluation & Safety Testing | 100+ EN/HI/Hinglish test queries, safety & hallucination checks, full pytest | Real measured report (`docs/EVALUATION_REPORT_V2.md`) |
| 16 | GitHub & Deployment Readiness | Updated `.gitignore`, `.env.example`, `Dockerfile`, PostgreSQL migration SQL, CI workflow | Clean gitignore rules & config verification |
