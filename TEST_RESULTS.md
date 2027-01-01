# Test Results

**Command:** `PYTHONPATH=/home/mohamed/automateyt/backend:/home/mohamed/automateyt /home/mohamed/automateyt/.venv/bin/python -m pytest /home/mohamed/automateyt/tests -v`  
**Result:** **10 passed in 37.90s** (0 failed, 0 skipped)

## Passed Tests
- `tests/e2e/test_full_pipeline.py::test_seed_1000_ideas` — PASSED (seeded 1,200 generated ideas with `>= 1000` inserted after deduplication)
- `tests/e2e/test_full_pipeline.py::test_full_e2e_video_pipeline` — PASSED (produced valid `1080x1920` H.264/AAC MP4 with burned captions, TTS audio, PNG thumbnail, QA score `>= 85`, mock Drive upload, mock private YouTube upload)
- `tests/e2e/test_full_pipeline.py::test_fastapi_endpoints_and_auth` — PASSED
- `tests/e2e/test_full_pipeline.py::test_telegram_authorization` — PASSED
- `tests/unit/test_core_backend.py::test_budget_guard_blocks_paid_services` — PASSED
- `tests/unit/test_core_backend.py::test_error_classification_and_backoff` — PASSED
- `tests/unit/test_core_backend.py::test_idea_dedup_and_atomic_reservation` — PASSED
- `tests/unit/test_core_backend.py::test_state_machine_transitions_and_idempotency` — PASSED
- `tests/unit/test_core_backend.py::test_job_idempotency_and_lease_recovery` — PASSED
- `tests/unit/test_core_backend.py::test_provider_scoring_and_selection` — PASSED

## Mocked vs Live Integrations
- **Live verified**: FastAPI, SQLAlchemy/SQLite, State Machine, Idea Deduplication, Job Queue & Lease Recovery, FFmpeg/FFprobe video+audio pipeline, Pillow thumbnails, QA scoring.
- **Mocked (no credentials supplied)**: Gemini (`MockTextAdapter`), Browser Video (`MockVideoProvider` generating real FFmpeg MP4s), TTS (`MockSilentTTSProvider`), Google Drive (`MockDriveClient`), YouTube (`MockYouTubeClient`), Telegram (authorization & command handler tested locally without live Bot API token).
