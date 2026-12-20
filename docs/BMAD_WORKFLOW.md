# Existing-project workflow

Installed Core Tools and Method 7.2.1 with Codex using Node 24.19, npm 11, Git and uv. Recreate the ignored skill files with `npx bmad-method install -m method -t codex -y --copy --no-telemetry`. Run `npx bmad-method status`. In Codex use /bmad setup and /bmad status. The installed bmad skill uses scripts/setup.py with --project-root, --skill and --root. Its setup and --status both returned current=true. The team configuration points to static/styles.css in a single repository.

The audit, existing architecture and feature inventory inform IMPLEMENTATION_PLAN.md. Used the installed bmad-build-auto oneshot workflow as implementation guidance. Analysis, UX checks, design, coding and QA were performed in this session. No separate agent sign-offs or full automated BMAD lifecycle are claimed.

[Official getting started guide](https://docs.bmad-method.org/start/build-your-first-change/)
