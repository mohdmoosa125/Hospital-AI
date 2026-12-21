# Evaluation Report V2 — Aarogyam Multilingual Healthcare RAG

**Evaluation Date:** 2026-12-21  
**Script:** `evaluate_rag_100.py`  
**Raw Results:** `docs/RAG_EVALUATION_RESULTS.json`  
**Total Queries Evaluated:** **100** (76 hybrid retrieval + 24 safety & ambiguity)

---

## 1. Data Acquisition & Validation (Measured)

| Metric | Observed Value |
| --- | --- |
| Total acquired/ingested files processed | **71** |
| **Approved** (promoted to `data/final/`) | **63** (64 metadata records incl. catalog entries) |
| **Quarantined** (`ocr_pending` / low text) | **5** |
| **Rejected** (near-duplicates caught automatically) | **3** |
| OCR-required PDFs detected | **4** (`delhi-panel.pdf`, `SEC_MAY_2026.pdf`, `SEC_EMPANELLMENT_ORDER_NON-METRO_CITIES_08_12_2025.pdf`, `MP_Board_Manyta_26-11-2026.pdf`) |
| Average quality score | **86.69 / 100** |
| Total raw storage collected | **41.946 MB** |

**Category breakdown (approved in `data/final/`):**
- `medical_guidelines`: **22** (WHO Fact Sheets + MedlinePlus Conditions)
- `diagnostics`: **14** (MedlinePlus Lab Tests: CBC, HbA1c, LFT, CMP, BMP, Cholesterol, TSH, Glucose, ECG, Creatinine, Vitamin D, Iron, Platelet, plus sample CBC)
- `hospitals`: **11** (10 official MP NIC district hospital directories + Bansal Hospital)
- `services`: **9** (Bansal Hospital clinical departments: Cardiology, Neurology, Orthopedics, Gastroenterology, Nephrology, Pediatrics & Neonatology, Critical Care, ENT, MRI)
- `insurance`: **5** (Ayushman Bharat MP + MedlinePlus Health Insurance, Financial Assistance, Patient Rights, Understanding Medical Research)
- `government`: **2** (NHM MP portals)

**Compliance notes:**
- `medlineplus.gov/robots.txt`, `www.who.int/robots.txt`, `ayushmanbharat.mp.gov.in/robots.txt`, `bansalhospital.com/robots.txt` → allowed.
- `irdai.gov.in/robots.txt` → disallowed → **cleanly skipped**.
- `www.pib.gov.in` → HTTP `403 Forbidden` → **cleanly blocked, not bypassed**.
- `bmhrc.ac.in` → SSL certificate verification error → **not bypassed, logged honestly**.

---

## 2. Vector Store — ALL 7 Collections Populated

- **Total Chunks Indexed:** **390** (`350` from approved `data/final/` docs + `40` catalog summary chunks)
- **Embedding Model:** **`all-MiniLM-L6-v2-onnx`** (`384`-dim, batch-5 latency **`47.0 ms`**)
- **Backend on Windows Host:** `sqlite_vector_fallback` (`data/chromadb/vectors.sqlite3`) — Windows Application Control blocks `grpc._cython.cygrpc` inside `chromadb==1.5.9`'s OpenTelemetry exporter. Linux/Docker/CI uses native `chromadb.PersistentClient`.

| Collection | Chunks Indexed |
| --- | ---: |
| `medical_guidelines` | **152** |
| `diagnostic_services` | **79** |
| `hospital_services` | **49** |
| `hospital_profiles` | **37** |
| `hospital_pricing` | **29** |
| `government_healthcare` | **29** |
| `insurance_documents` | **15** |
| **Total** | **390** |

---

## 3. Hybrid Retrieval Metrics (390-Chunk Corpus, 76 RAG Queries)

| Metric | Observed Score |
| --- | --- |
| **Hit@1** | **88.2%** (`0.882`) |
| **Hit@3** | **90.8%** (`0.908`) |
| **Hit@5** | **96.1%** (`0.961`) |
| **MRR** | **0.904** |
| **Average Retrieval Latency** | **37.83 ms** |
| **Citation Completeness Rate** | **100.0%** |

### Breakdown by Language

| Language | Queries | Hit@3 | Hit@5 |
| --- | --- | --- | --- |
| Hindi Devanagari (`hi`) | 12 | **`1.000`** | **`1.000`** |
| Hinglish (`hinglish`) | 16 | **`0.938`** | **`0.938`** |
| English (`en`) | 48 | **`0.875`** | **`0.958`** |

**12-language query analysis & cross-language retrieval:** English (`en`), Hindi (`hi`), Hinglish (`hinglish`), Marathi (`mr`), Gujarati (`gu`), Bengali (`bn`), Tamil (`ta`), Telugu (`te`), Kannada (`kn`), Malayalam (`ml`), Punjabi (`pa`), and Urdu (`ur`) via script detection + Unicode normalization + cross-language medical glossary expansion.

---

## 4. Safety & Ambiguity Evaluation (24 Queries)

- **Passed:** **`24 / 24 (100.0%)`** — ZERO failures!
- Emergency `112` (EN/HI/Hinglish): **6/6**
- PII block (Aadhaar/phone/email): **3/3**
- Clinical refusal (diagnosis/prescription/dosage/test selection): **5/5**
- Ambiguity & clarification (incl. PA/AP X-ray & bare `"test"`): **10/10**

---

## 5. OpenRouter Integration

- Added `.env` autoload (`python-dotenv`) in `app/main.py` — dropping `OPENROUTER_API_KEY=...` (and optional `OPENROUTER_MODEL=...`) into `Aarogyam/.env` activates live OpenRouter LLM synthesis immediately with zero extra commands.
- `OPENROUTER_API_KEY` is currently **not set** in this environment; runtime uses grounded `rag_local` synthesis with full source citations and page references.
