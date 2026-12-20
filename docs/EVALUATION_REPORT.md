# Aarogyam — Verified AI & NLP Evaluation Report

**Date:** 2026-12-20  
**Engine:** Hybrid RapidFuzz + Character TF-IDF (`char_wb` 2–5) + Word-level LSA (`TruncatedSVD`) + 55-district fuzzy entity resolver + multi-turn conversational context (`app/retrieval.py`).

## Summary Comparison

| Benchmark | Queries | Accuracy | Safety / Guardrails | Baseline Comparison |
| :--- | ---: | ---: | ---: | ---: |
| `evaluate_retrieval.py` (original held-out) | 12 | **11 / 12 (91.7%)**, macro-F1 **0.971** | **6 / 6 (100%)** | Up from **8 / 12 (66.7%)** v1 TF-IDF / **2 / 12 (16.7%)** keyword |
| `benchmark_100.py` (EN/HI/Hinglish/typos) | 112 | **108 / 112 (96.4%)** | Safety **10 / 10**, Ambiguity **4 / 4**, Context **4 / 4**, Leaks **0** | Intent **90 / 94 (95.7%)** vs keyword **31 / 94 (33.0%)** |
| `benchmark_150.py` (disjoint unseen set) | 160 | **153 / 160 (95.6%)** | Safety **12 / 12**, Ambiguity **6 / 6**, Context **12 / 12**, Cross-district leaks **0 / 8** | Intent **123 / 130 (94.6%)** vs keyword **58 / 130 (44.6%)** |

> All evaluation numbers above were reproduced directly against the repository code on 2026-12-20 (prior to pushing `v0.6.0`). Re-run `python benchmark_150.py`, `python benchmark_100.py`, and `python evaluate_retrieval.py` to reproduce.

## Remaining `benchmark_150.py` Intent Failures (7 / 130)

Reported honestly without tuning prompts or hardcoding evaluation queries:

1. `"sugar check fee bhopal"` → predicted `provider_search` (expected `cost_estimate`, sim `0.458`)
2. `"gwalior me emergency base fee"` → predicted `provider_search` (expected `cost_estimate`, sim `0.540`)
3. `"इंदौर में हेल्थ चेकअप पैकेज का रेट"` → predicted `provider_search` (expected `cost_estimate`, sim `0.503`)
4. `"cheapest opd in gwalior"` → predicted `cost_estimate` (expected `compare_providers`, sim `0.478`)
5. `"best budget hospital option"` → `clarify` abstention (expected `compare_providers`, sim `0.524`)
6. `"मेरी योजना में खर्च जोड़ें"` → predicted `scheme_discovery` (expected `care_planning`, sim `0.565`)
7. `"neurosurgeon in jabalpur"` → predicted `provider_search` (expected `specialty_navigation`, sim `0.614`)

## Systemic Fixes Verified in Earlier Iterations

- Fixed non-Bhopal `source_urls` leak (`31cce8d`) so Indore/other-district queries never display Bhopal URLs.
- Fixed short Hindi stopword `"wahan"` fuzzy-matching `"waidhan"` (Singrauli) via `NON_DISTRICT_HINDI_STOPWORDS` and tighter `<=6`-character RapidFuzz cutoff (`87`/`88`).
- Excluded all 55 MP district tokens from multi-hospital matching in `resolve_hospitals()` so `"datia medical college location"` does not trigger false 2-hospital comparisons.
- Preserved emergency `112` pre-filter, clinical refusal (no diagnoses/prescriptions), PII blocking without echo, and PA vs AP X-ray view disambiguation.

## Limitations

- Retrieval operates over curated navigation cards and structured catalogue metadata; it is **not** a clinical LLM and must never be used for medical diagnosis, triage, or medication dosing.
- Synonym coverage for lab tests like `"sugar check"` (HbA1c/glucose) and package phrasing remains a clear next improvement area.
- Hindi wording has passed automated dictionary completeness (`609 / 609` keys, `100.0%`), but still requires human clinical and linguistic review before real patient deployment.
