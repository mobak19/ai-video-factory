# User Guide

## Adding Ideas
- **API**: `POST /api/v1/ideas/import` (JSON) or `POST /api/v1/ideas/import-csv` (CSV).
- **Batch Generator**: `POST /api/v1/ideas/generate` can seed 1,000+ deduplicated ideas across configurable categories.

## Telegram Remote Control
Send commands from your authorized Telegram account:
- `/status` — Current mode, today's counts, disk usage, next scheduled run.
- `/pause` / `/resume` — Safely pause or resume new job dispatch.
- `/stop` — Graceful shutdown after saving checkpoints.
- `/providers` / `/errors` / `/storage` — Inspect health and unresolved issues.

## Manual Intervention
If a project enters `WAITING_FOR_HUMAN`, inspect `human_action_required` in the dashboard or `GET /api/v1/projects/{id}`, resolve the issue (e.g., reauthenticate a provider or edit a script), then call `POST /api/v1/projects/{id}/retry`.
