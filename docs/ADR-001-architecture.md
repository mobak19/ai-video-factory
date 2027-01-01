# ADR-001: System Architecture & FlowStack Integration

**Date:** 2026-12-30  
**Status:** Accepted

## Context
We are building an autonomous AI YouTube Shorts Video Factory targeting 1 video/day (30–60s, 9:16, 1080×1920, H.264/AAC, 30 FPS) at **$0 target operating cost**, with checkpoint-based recovery, budget guards, and integration with the existing automation platform at `/home/mohamed/n8n-skill` (FlowStack).

## Existing Platform Inspection (`/home/mohamed/n8n-skill`)
FlowStack is a local Python workflow automation platform with:
- **Core engine**: `Node`, `NodeConnection`, `NodeRegistry`, `Workflow`, `ExecutionEngine` (`python/core/`).
- **Storage**: SQLite (`~/.n8n-skill/workflows.db`) with `workflows`, `executions`, `saved_projects`, `api_keys` (masked), `mcp_configs`, `custom_nodes`.
- **Web UI & API**: `ThreadingHTTPServer` on `127.0.0.1:5678` serving `/`, `/api/workflows`, `/api/execute`, `/api/node-types`, and `/api/github/*`.
- **Cloud Runner**: `python/github_runner.py` (stdlib-only) that pushes workflows to GitHub Actions for cron-based cloud execution.

### Gaps in FlowStack for Video Factory Workload
1. **Not standard n8n JSON**: FlowStack uses its own `{nodes: {...}, connections: {...}}` schema.
2. **No native webhook listener or background cron daemon** in `__main__.py` (scheduled triggers in cloud rely on GitHub Actions `github_runner.py`).
3. **No long-running job locking, exponential backoff retries, or checkpoint state machine** in `ExecutionEngine`.
4. **No secret encryption** (`api_keys` only stores masked strings; `github_runner.py` uses `{{ secrets.NAME }}`).
5. **No FFmpeg / Playwright workers** built in.

## Decision
1. **Control Plane (FlowStack + Backend Scheduler)**:
   - Reuse FlowStack for visual workflow design, GitHub Actions cloud triggering, and modular orchestration.
   - Create **17 modular FlowStack workflows** in `automation/workflows/` using FlowStack's native JSON schema.
   - Create **Video Factory custom nodes** in `automation/flowstack_nodes/` (and installable into `/home/mohamed/n8n-skill` via script/plugin) that call the Backend API over authenticated HTTP (`X-Internal-API-Key`).
2. **Backend API & State Plane (FastAPI + SQLAlchemy + PostgreSQL/SQLite)**:
   - FastAPI serves REST endpoints (`/api/v1/*`), webhook receivers (`/api/v1/webhooks/*`), and OpenAPI docs.
   - Explicit 23-state Project State Machine with idempotency keys, optimistic/row-level locking, and checkpoints.
   - SQLite (`aiosqlite`) for zero-cost local dev/single-node; PostgreSQL (`asyncpg`) for Docker/cloud production.
3. **Execution Plane (Modular Workers)**:
   - `text_worker`: Gemini adapter + mock fallback, script validation, scene planning, prompt optimization, metadata.
   - `browser_worker`: Playwright + Chromium with persistent profiles, selector configs, and strict compliance (no CAPTCHA/anti-bot bypass).
   - `video_worker`: FFmpeg/FFprobe normalization, audio inspection, TTS adapter, concatenation, ASS/SRT captions, Pillow thumbnails, QA scoring.
   - `storage_worker`: Google Drive resumable uploads, folder hierarchy, disk/Drive monitoring, retention cleanup.
   - `publishing_worker`: YouTube Data API v3 resumable upload, duplicate reconciliation, `PRIVATE` default.
   - `watchdog`: Heartbeats, lease expiration recovery, circuit breakers, Telegram alerts, daily reports.
4. **Dashboard**:
   - Responsive dark-mode React + TypeScript + Tailwind UI (`dashboard/`) served via Vite/Nginx in Docker, plus a zero-build fallback served directly by FastAPI when Node.js is absent on the host.
