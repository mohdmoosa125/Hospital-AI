# Existing AI & Agent Analysis

## Current Implementation Review

| Component | Current Behavior | Strengths | Weaknesses | Decision |
| --- | --- | --- | --- | --- |
| `app/retrieval.py` | Safety regexes + RapidFuzz + Hinglish dictionary + char TF-IDF + word LSA + entity priors | Zero-latency offline safety gates (`block_pii`, `emergency` 112, `refuse_clinical`), multi-turn context, PA/AP disambiguation, zero cross-district leakage | Cannot answer unstructured questions over PDFs, guidelines, hospital brochures, or insurance documents; no dense embeddings or reranking | **KEEP & REUSE** safety gates, normalization, and entity extractors as pre-processing stage in the new orchestrator |
| `app/orchestrator.py` | Intercepts knee/orthopaedics and Bhopal directory queries; hardcodes `mode="deterministic_demo"` | Preserves verified Bhopal hospital links & Jan 2025 JP MRI rates | Not a general orchestrator; does not call RAG, ChromaDB, or OpenRouter; mixes directory lookup and price formatting | **REPLACE** with modular central Healthcare Orchestrator (`app/orchestrator.py`) calling specialist modules |
| `app/services/llm/openrouter_client.py` | Sends `"Reply only 0 or 1"` for 2 hardcoded topics | Respects zero-PII boundary; discovers free models | Useless for grounded RAG answers, summarization, multilingual generation, structured output, token/latency tracking, or caching | **REPLACE** with full `OpenRouterGateway` while keeping `choose()` backward-compatible for `app/reports.py` and existing tests |
| `app/services/llm/model_router.py` | Picks first 2 free text models | Avoids paid surprises | Doesn't prioritize configured model when not in filtered list, lacks capability/context checks or fallback chain | **ENHANCE** with configured → fallback → free model chain and health tracking |
| `app/reports.py` | Extracts CBC values from 1–4 page PDFs via `pypdfium2` regex | Strictly bounded, RAM-only, consent-header check | Only supports 4 English CBC markers; no table extraction | **REUSE** for sample CBC route; build full PDF extraction pipeline in `Scraper/` + `app/rag/` |

## Architectural Evaluation: LangGraph vs Modular Orchestrator

**Decision:** Use a **clean, typed Python central orchestrator** (`app/orchestrator.py`) with dedicated specialist services rather than adding heavy LangGraph / LangChain dependencies.

**Why:**
1. Healthcare navigation requires **deterministic ordering**: `PII Block → Emergency 112 → Clinical Refusal → Structured DB Query (exact prices) → Hybrid RAG Retrieval → Grounded OpenRouter Synthesis → Citation & Safety Verification`.
2. Adding LangGraph + LangChain Core adds large dependency overhead, slower cold starts on Render Free, and unnecessary abstraction without improving accuracy or safety for this workload.
3. The modular Python orchestrator cleanly implements all 8 specialist responsibilities as testable, independently callable components:
   1. **Safety & Validation** (`app/retrieval.py` guards + `app/rag/safety.py` citation/hallucination checks)
   2. **Multilingual Processing** (`app/rag/multilingual.py` EN/HI/Hinglish detection & normalization)
   3. **Healthcare Navigator** (`app/orchestrator.py` central router)
   4. **Hospital Discovery** (`app/db.py` + `app/bhopal_directory.py` + `app/ranker.py`)
   5. **Medical Cost Estimator** (`app/estimator.py` + `app/optimizer.py` — deterministic math only)
   6. **Document Intelligence** (`app/bill_analyzer.py` + `app/reports.py` + `Scraper/cleaning/`)
   7. **Knowledge Retrieval** (`app/rag/retriever.py` — ChromaDB vector + BM25 + RRF + reranker)
   8. **Medical Information Synthesis** (`app/services/llm/openrouter_client.py` — grounded answer generation with citations & deterministic fallback)
