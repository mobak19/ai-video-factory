# Autonomous AI YouTube Video Factory

A modular, fault-tolerant autonomous system that generates, processes, validates, stores, and publishes YouTube Shorts (9:16, 1080×1920, H.264/AAC, 30 FPS) with checkpoint-based recovery, budget guards (`$0` target), and FlowStack (`/home/mohamed/n8n-skill`) orchestration.

## Architecture
- **Control Plane**: FlowStack (`automation/workflows/*.json`, `automation/flowstack_nodes/`) + APScheduler (`Africa/Cairo` DST-aware).
- **Backend & State**: FastAPI (`backend/app/main.py`) + 13-table SQLAlchemy schema (`PostgreSQL` / `SQLite`) + 23-state Project State Machine.
- **Workers**:
  - `workers/text_worker/`: Gemini + Mock text adapters, script validation, scene planning, metadata, 1,000+ idea generator.
  - `providers/video/`: `VideoProvider` interface, `MockVideoProvider` (FFmpeg), `BaseBrowserVideoProvider` (Playwright).
  - `workers/video_worker/`: FFmpeg normalization, concatenation, SRT/ASS captions, Pillow thumbnails, 0–100 QA scoring.
  - `workers/storage_worker/`: Google Drive resumable uploads & folder hierarchy.
  - `workers/publishing_worker/`: YouTube Data API v3 (`PRIVATE` default, duplicate reconciliation).
  - `workers/telegram_bot.py` & `workers/watchdog.py`: Authorized remote control, alerts, lease recovery, circuit breakers.

## Quick Start
```bash
cp .env.example .env
./scripts/install.sh
make test
make run
```
Open `http://127.0.0.1:8000/` for the Admin Dashboard and `http://127.0.0.1:8000/docs` for OpenAPI.

## Docker Deployment
```bash
cp .env.example .env
docker compose up -d --build
```
