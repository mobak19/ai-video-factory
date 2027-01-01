"""Unit tests for Phase 2: Backend, State Machine, Ideas, Jobs, Budget Guard, Provider Router."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure backend is importable
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.config import Settings
from app.database.session import Base
from app.models.enums import ErrorCategory, IdeaStatus, JobType, ProjectState, ProviderHealth
from app.models.models import Project, Provider
from app.schemas.schemas import IdeaCreate
from app.services.error_service import classify_exception, compute_next_retry
from app.services.idea_service import import_ideas, normalize_topic, reserve_next_idea
from app.services.job_service import acquire_next_job, complete_job, enqueue_job, fail_job, recover_expired_leases
from app.services.provider_service import score_provider, select_best_provider
from app.services.state_machine import InvalidStateTransitionError, transition_project_state


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


def test_budget_guard_blocks_paid_services():
    s = Settings(ALLOW_PAID_SERVICES=False, MONTHLY_BUDGET_USD=0.0)
    assert s.is_billable_allowed(0.0) is True
    assert s.is_billable_allowed(0.01) is False

    s_paid = Settings(ALLOW_PAID_SERVICES=True, MONTHLY_BUDGET_USD=5.0, STOP_ON_BILLABLE_USAGE=True)
    assert s_paid.is_billable_allowed(3.0) is True
    assert s_paid.is_billable_allowed(6.0) is False


def test_error_classification_and_backoff():
    cat, rec, human = classify_exception(RuntimeError("401 Authentication expired"))
    assert cat == ErrorCategory.AUTHENTICATION_ERROR
    assert rec is False
    assert human is True

    cat2, rec2, _ = classify_exception(TimeoutError("Generation timed out"))
    assert cat2 == ErrorCategory.GENERATION_TIMEOUT
    assert rec2 is True

    assert compute_next_retry(1, 4) is not None
    assert compute_next_retry(4, 4) is None


@pytest.mark.asyncio
async def test_idea_dedup_and_atomic_reservation(db_session: AsyncSession):
    ideas = [
        IdeaCreate(topic="Why the Ocean is Blue!", category="Science", priority=8),
        IdeaCreate(topic="why the ocean is blue", category="Science", priority=5),  # exact norm dup
        IdeaCreate(topic="How Black Holes Evaporate", category="Space", priority=10),
    ]
    res = await import_ideas(db_session, ideas)
    assert res["inserted"] == 2
    assert res["duplicates_skipped"] == 1

    first = await reserve_next_idea(db_session)
    assert first is not None
    assert first.topic == "How Black Holes Evaporate"
    assert first.status == IdeaStatus.RESERVED.value

    second = await reserve_next_idea(db_session)
    assert second is not None
    assert second.topic == "Why the Ocean is Blue!"

    third = await reserve_next_idea(db_session)
    assert third is None


@pytest.mark.asyncio
async def test_state_machine_transitions_and_idempotency(db_session: AsyncSession):
    p = Project(project_name="Test Short")
    db_session.add(p)
    await db_session.flush()

    changed = await transition_project_state(db_session, p, ProjectState.TOPIC_RESERVED)
    assert changed is True
    assert p.status == ProjectState.TOPIC_RESERVED.value

    # Idempotent repeat transition
    changed_again = await transition_project_state(db_session, p, ProjectState.TOPIC_RESERVED)
    assert changed_again is False

    # Invalid transition
    with pytest.raises(InvalidStateTransitionError):
        await transition_project_state(db_session, p, ProjectState.PUBLISHED)


@pytest.mark.asyncio
async def test_job_idempotency_and_lease_recovery(db_session: AsyncSession):
    j1 = await enqueue_job(db_session, job_type=JobType.GENERATE_SCRIPT, idempotency_key="key-1")
    j2 = await enqueue_job(db_session, job_type=JobType.GENERATE_SCRIPT, idempotency_key="key-1")
    assert j1.id == j2.id

    acquired = await acquire_next_job(db_session, worker_id="w1", lease_seconds=-5)  # already expired
    assert acquired is not None
    assert acquired.id == j1.id

    recovered = await recover_expired_leases(db_session)
    assert j1.id in recovered
    assert j1.status == "RETRYING"


@pytest.mark.asyncio
async def test_provider_scoring_and_selection(db_session: AsyncSession):
    p1 = Provider(
        name="mock_free",
        provider_type="mock",
        adapter_name="mock_video",
        enabled=True,
        priority=1,
        health_status=ProviderHealth.HEALTHY.value,
        is_paid=False,
        supported_durations=[5, 8],
        supported_aspect_ratios=["9:16"],
    )
    p2 = Provider(
        name="paid_api",
        provider_type="official_api",
        adapter_name="paid",
        enabled=True,
        priority=1,
        health_status=ProviderHealth.HEALTHY.value,
        is_paid=True,
    )
    db_session.add_all([p1, p2])
    await db_session.flush()

    selected = await select_best_provider(db_session, requested_duration=5, requested_aspect_ratio="9:16")
    assert selected is not None
    assert selected[0].name == "mock_free"
    assert score_provider(p1) > 0.5


@pytest.mark.asyncio
async def test_tts_and_google_flow_template():
    from app.core.config import get_settings
    from providers.tts.adapter import EdgeTTSProvider, MockSilentTTSProvider, get_tts_provider
    from providers.video.browser_provider import BaseBrowserVideoProvider

    assert isinstance(get_tts_provider(), MockSilentTTSProvider)
    os.environ["TTS_PROVIDER"] = "edge"
    get_settings.cache_clear()
    try:
        assert isinstance(get_tts_provider(), EdgeTTSProvider)
    finally:
        os.environ["TTS_PROVIDER"] = "mock"
        get_settings.cache_clear()

    flow = BaseBrowserVideoProvider("google_flow", str(ROOT / "providers" / "google_flow.yaml"))
    hc = await flow.health_check()
    assert hc["healthy"] is False
    assert hc["status"] == "DISABLED"
