# Implementation Plan

Patient stories and acceptance criteria

1. Ask about knee pain in Bhopal. Preserve safety interruptions and ask for missing location. Only matching listings and indicative fees may appear.
2. Compare three synthetic providers and calculate costs from linked prices. Unknown fees must stay unknown.
3. Review a sample report with explicit consent. Extract values locally, explain terms without interpretation and retain no upload.
4. Track an appointment and expense through the existing consented plan. Verify navigation on three viewport widths and preserve both languages.

Keep static UI, SQLite and existing scoring. Use constrained optional model output with local fallback. Avoid separate infrastructure or durable patient identifiers.
