"""End-to-end and integration tests for the Autonomous AI YouTube Video Factory."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.database.session import Base
from app.main import create_app
from app.models.enums import ProjectState
from app.models.models import Project
from app.services.idea_service import import_ideas
from workers.pipeline_runner import run_project_pipeline
from workers.telegram_bot import handle_telegram_command, is_chat_authorized
from workers.text_worker.idea_generator import generate_idea_batch
from workers.video_worker.inspector import probe_media


@pytest_asyncio.fixture
async def e2e_db(tmp_path: Path):
    os.environ["DATA_DIR"] = str(tmp_path / "data")
    get_settings.cache_clear()
    db_file = tmp_path / "e2e.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_seed_1000_ideas(e2e_db: AsyncSession):
    categories = [
        "Science", "Technology", "Space", "Nature", "History",
        "Engineering", "Psychology", "Geography", "Education", "General Knowledge",
    ]
    batch = await generate_idea_batch(categories, count_per_category=120)
    assert len(batch) == 1200
    res = await import_ideas(e2e_db, batch)
    assert res["inserted"] >= 1000


@pytest.mark.asyncio
async def test_full_e2e_video_pipeline(e2e_db: AsyncSession, tmp_path: Path):
    # Seed one idea
    batch = await generate_idea_batch(["Science"], count_per_category=1)
    await import_ideas(e2e_db, batch)

    project = Project(project_name="E2E Bioluminescence Short", target_duration=30)
    e2e_db.add(project)
    await e2e_db.flush()

    result = await run_project_pipeline(e2e_db, project.id, publish_to_youtube=True)

    assert result["status"] == ProjectState.COMPLETED.value
    assert result["quality_score"] >= 85.0
    assert Path(result["final_video_path"]).exists()
    assert Path(result["thumbnail_path"]).exists()
    assert result["youtube_url"].startswith("https://youtube.com/shorts/mock_yt_")

    # Verify actual MP4 properties with ffprobe
    info = await probe_media(result["final_video_path"])
    v_streams = [s for s in info["streams"] if s["codec_type"] == "video"]
    a_streams = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert len(v_streams) == 1
    assert v_streams[0]["width"] == 1080
    assert v_streams[0]["height"] == 1920
    assert v_streams[0]["codec_name"] == "h264"
    assert len(a_streams) == 1
    assert a_streams[0]["codec_name"] == "aac"


def test_fastapi_endpoints_and_auth():
    app = create_app()
    with TestClient(app) as client:
        # Health is public
        r_health = client.get("/api/v1/health/live")
        assert r_health.status_code == 200

        # Protected endpoint rejects missing auth
        r_unauth = client.get("/api/v1/projects")
        assert r_unauth.status_code == 401

        # Protected endpoint accepts internal API key
        key = get_settings().INTERNAL_API_KEY
        r_auth = client.get("/api/v1/projects", headers={"X-Internal-API-Key": key})
        assert r_auth.status_code == 200

        # Dashboard fallback HTML is served
        r_dash = client.get("/")
        assert r_dash.status_code == 200
        assert "Autonomous AI Video Factory" in r_dash.text


@pytest.mark.asyncio
async def test_telegram_authorization():
    os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = "123456789"
    get_settings.cache_clear()
    assert is_chat_authorized(123456789) is True
    assert is_chat_authorized(999999) is False
    unauth_reply = await handle_telegram_command(999999, "/status")
    assert unauth_reply == "Unauthorized."
    help_reply = await handle_telegram_command(123456789, "/help")
    assert "/status" in help_reply
    get_settings.cache_clear()
