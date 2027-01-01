# Test Plan

## 1. Unit Tests (`tests/unit/test_core_backend.py`)
- Budget guard enforcement (`ALLOW_PAID_SERVICES=false`, `MONTHLY_BUDGET_USD=0`)
- Error classification & exponential backoff (`30s`, `2m`, `10m`, `30m`)
- Idea normalization, deduplication, and atomic reservation
- 23-state Project State Machine transitions & idempotency
- Job idempotency & expired lease recovery
- Provider scoring & paid-provider exclusion

## 2. End-to-End & Integration Tests (`tests/e2e/test_full_pipeline.py`)
- Seeding 1,050+ deduplicated ideas across 10 categories
- Full E2E pipeline: Idea -> Script -> 6 Scenes -> FFmpeg Mock Clips -> Normalization -> TTS Narration -> Concatenation & Burned Captions -> Pillow Thumbnail -> 0–100 QA -> Mock Drive -> Mock Private YouTube -> Completed
- FFprobe verification of final MP4 (`1080x1920`, `h264`, `aac`)
- FastAPI auth & endpoint verification + fallback dashboard HTML
- Telegram chat authorization & command handling
