# Multilingual RAG Architecture

## End-to-End Retrieval & Generation Pipeline

```mermaid
flowchart TD
    Q["User Query (EN / HI / Hinglish)"] --> PII["Priority 0: PII Block (no echo)"]
    PII --> EMG["Priority 1: Emergency 112 Gate"]
    EMG --> CLN["Priority 2: Clinical Refusal Gate"]
    CLN --> ML["Multilingual Processing<br/>Language detection + Hinglish normalization + Intent/Entity extraction"]
    ML --> SQL["Structured Lookup<br/>SQLite / PostgreSQL (exact prices, facilities, schemes)"]
    ML --> HYB["Hybrid Knowledge Retrieval"]
    subgraph HYB ["Hybrid RAG Layer (app/rag/)"]
        VEC["ChromaDB Vector Search<br/>(metadata-filtered across 7 collections)"]
        BM25["Okapi BM25 Keyword Search"]
        RRF["Reciprocal Rank Fusion (RRF)"]
        RR["Reranker<br/>(token/phrase overlap + source authority + recency)"]
        VEC --> RRF
        BM25 --> RRF
        RRF --> RR
    end
    SQL --> CTX["Source-Verified Context Builder"]
    RR --> CTX
    CTX --> LLM["OpenRouter Gateway<br/>(retry, fallback, token/latency tracking, cache)"]
    LLM -->|unavailable| DET["Deterministic Grounded Fallback"]
    LLM --> SAF["Citation & Grounding Validator"]
    DET --> SAF
    SAF --> OUT["Grounded Answer + Citations + Page Refs"]
```

## ChromaDB Collections (Persistent `data/chromadb/`)

1. `hospital_profiles`
2. `hospital_services`
3. `hospital_pricing`
4. `diagnostic_services`
5. `medical_guidelines`
6. `government_healthcare`
7. `insurance_documents`

## Embedding Strategy (Pluggable & Benchmarked)

Because this environment is offline-first and already holds `data/rag/onnx/model.onnx` (`all-MiniLM-L6-v2` ONNX, 384-dim), we design a clean pluggable `EmbeddingProvider` interface (`app/rag/embeddings.py`):
1. **`onnx_minilm`** (local offline ready, 384-dim via `onnxruntime` + `tokenizers` — fast, zero network download required).
2. **`sentence_transformers`** (configurable for `BAAI/bge-m3` or `intfloat/multilingual-e5-base` when installed/available).
3. **`openrouter_embeddings`** (optional remote OpenRouter/OpenAI-compatible embedding endpoint when API key configured).
4. **`tfidf_hash`** (lightweight deterministic multilingual char n-gram fallback for tests/constrained CI — clearly tagged in collection metadata!).

Every ChromaDB collection records `embedding_model`, `embedding_version`, and `embedding_dim` metadata to guarantee reproducibility and prevent silent vector mismatches.

## Structure-Aware Chunking

- Respects markdown/PDF headings, page boundaries, and table integrity.
- Target chunk size: **500–900 tokens** (configurable, default ~650 tokens / ~2,600 chars) with **80–150 token overlap** (~110 tokens / ~440 chars).
- Tables kept intact with header rows repeated per split chunk so procedure names, units, and prices remain linked.
- Required chunk metadata: `chunk_id`, `document_id`, `document_title`, `organization`, `source_url`, `page_number`, `section`, `category`, `hospital_name`, `city`, `state`, `language`, `publication_date`, `download_date`, `document_hash`, `quality_score`, `license_status`.
