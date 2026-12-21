# Current Architecture — Aarogyam (Baseline)

## Request Flow (Before Refactor)

```mermaid
flowchart LR
    U["Browser (EN/HI/Hinglish)<br/>static/index.html + app.js"]
    U -->|"/api/catalog, /api/districts"| DB[("SQLite (read-only)<br/>data/catalog.sqlite3")]
    U -->|"/api/estimate"| EST["app/estimator.py"]
    U -->|"/api/compare"| RNK["app/ranker.py"]
    U -->|"/api/optimize"| OPT["app/optimizer.py"]
    U -->|"/api/schemes/match"| SCH["app/schemes_engine.py"]
    U -->|"/api/bills/analyze"| BILL["app/bill_analyzer.py<br/>(RAM + Tesseract)"]
    U -->|"/api/medical-documents/summarize"| REP["app/reports.py<br/>(pypdfium2 + stub OpenRouter)"]
    U -->|"/api/guide"| RET["app/retrieval.py<br/>(RapidFuzz + TF-IDF + LSA)"]
    RET --> ORC["app/orchestrator.py<br/>(hardcoded deterministic_demo)"]
    ORC --> BPL["app/bhopal_directory.py"]
    EST --> DB
    RNK --> DB
    OPT --> DB
    SCH --> DB
    BILL --> DB
    RET --> DB
    REP -.->|"topic tag only (0 or 1)"| LLM["app/services/llm/openrouter_client.py"]
```

## Key Observations

1. **Single-origin architecture:** `app/main.py` serves both REST APIs and static vanilla ES modules (`static/`). No bundler or separate frontend server.
2. **Data layer:** `app/db.py` seeds SQLite transactionally from `data/*.json` (if present) or `fixtures/synthetic/*.json` (`synthetic_demo` fallback), then opens SQLite read-only (`?mode=ro`).
3. **No RAG vector layer:** `data/rag/` contains `onnx/model.onnx` and `pdfs/delhi-panel.pdf`, but zero application code reads them.
4. **Disconnected LLM stub:** `app/services/llm/openrouter_client.py` is only used by `app/reports.py` to pick between two static titles (`0` or `1`). It is completely disconnected from `/api/guide`.
5. **Memory-only client state:** `My Plan` stays strictly in browser RAM; only `aarogyam_lang` persists in `localStorage`.
