# Decision boundaries

* Navigation uses the existing hybrid retrieval safety gates, then district and specialty resolution for knee queries. An absent district prompts clarification. No matching listing produces no price.
* Discovery reads facilities from SQLite and exact district matches. Estimates use app/estimator.py. Comparison uses app/ranker.py and only comparable evidence. Existing controls handle location, facilities and budget.
* Planning uses the existing browser session, consent, planned and actual amounts, PDF and calendar reminders.
* Reports extract text locally or OCR textless pages. Only a small CBC vocabulary is recognized. Results contain transcribed values and definitions, with no clinical interpretation. See [MedlinePlus CBC](https://medlineplus.gov/lab-tests/complete-blood-count-cbc/).
* OpenRouter is optional. Only a fixed topic and two prewritten descriptions are sent. A valid model response selects one. Raw queries, document values and uploads stay out of prompts. The gateway checks text capabilities and prefers configured models, then free options. Explicit model IDs could incur costs. HTTP 429 immediately selects local output. Other request failures allow bounded retries. No token streaming for a single index. See [OpenRouter](https://openrouter.ai/docs/quickstart).

This is a modular implementation. The guide coordinates specialist lookup and prices. Other tools have their own routes and UI, with no general-purpose agent graph.
