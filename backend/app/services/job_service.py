"""Idempotent job queue, lease locking, heartbeat renewal, and stuck-job recovery."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ErrorCategory, JobStatus, JobType
from app.models.models import Job
from app.services.error_service import compute_next_retry, record_error


async def enqueue_job(
    db: AsyncSession,
    *,
    job_type: JobType,
    idempotency_key: str,
    project_id: Optional[UUID] = None,
    scene_id: Optional[UUID] = None,
    provider_id: Optional[UUID] = None,
    input_payload: Optional[Dict[str, Any]] = None,
    priority: int = 5,
    max_attempts: int = 4,
) -> Job:
    """Create a job idempotently; returns existing job if idempotency_key already exists."""
    existing = (
        await db.execute(select(Job).where(Job.idempotency_key == idempotency_key))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    job = Job(
        project_id=project_id,
        scene_id=scene_id,
        provider_id=provider_id,
        job_type=job_type.value,
        status=JobStatus.PENDING.value,
        priority=priority,
        max_attempts=max_attempts,
        input_payload=input_payload or {},
        idempotency_key=idempotency_key,
    )
    db.add(job)
    await db.flush()
    return job


async def acquire_next_job(
    db: AsyncSession,
    *,
    worker_id: str,
    job_types: Optional[List[JobType]] = None,
    lease_seconds: int = 300,
) -> Optional[Job]:
    """Acquire the next eligible pending/retrying job with a lease lock."""
    now = datetime.now(timezone.utc)
    stmt = select(Job).where(
        or_(
            Job.status == JobStatus.PENDING.value,
            and_(
                Job.status == JobStatus.RETRYING.value,
                or_(Job.next_retry_at.is_(None), Job.next_retry_at <= now),
            ),
        )
    )
    if job_types:
        stmt = stmt.where(Job.job_type.in_([jt.value for jt in job_types]))

    stmt = stmt.order_by(Job.priority.desc(), Job.created_at.asc()).limit(1)
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        return None

    job.status = JobStatus.RUNNING.value
    job.worker_id = worker_id
    job.attempt_count += 1
    job.started_at = job.started_at or now
    job.last_attempt_at = now
    job.heartbeat_at = now
    job.locked_until = now + timedelta(seconds=lease_seconds)
    await db.flush()
    return job


async def renew_job_heartbeat(db: AsyncSession, job_id: UUID, worker_id: str, lease_seconds: int = 300) -> bool:
    job = (await db.execute(select(Job).where(Job.id == job_id, Job.worker_id == worker_id))).scalar_one_or_none()
    if job is None:
        return False
    now = datetime.now(timezone.utc)
    job.heartbeat_at = now
    job.locked_until = now + timedelta(seconds=lease_seconds)
    await db.flush()
    return True


async def complete_job(db: AsyncSession, job: Job, output_payload: Optional[Dict[str, Any]] = None) -> Job:
    now = datetime.now(timezone.utc)
    job.status = JobStatus.COMPLETED.value
    job.output_payload = output_payload or {}
    job.locked_until = None
    job.completed_at = now
    await db.flush()
    return job


async def fail_job(
    db: AsyncSession,
    job: Job,
    *,
    category: ErrorCategory,
    message: str,
    recoverable: bool = True,
    stack_trace: Optional[str] = None,
) -> Job:
    """Mark a job failed or schedule exponential backoff retry."""
    next_retry = compute_next_retry(job.attempt_count, job.max_attempts) if recoverable else None
    job.error_code = category.value
    job.error_message = message
    job.locked_until = None

    if next_retry is not None:
        job.status = JobStatus.RETRYING.value
        job.next_retry_at = next_retry
    else:
        job.status = JobStatus.FAILED.value

    await record_error(
        db,
        category=category,
        message=message,
        project_id=job.project_id,
        job_id=job.id,
        worker_id=job.worker_id,
        error_code=category.value,
        stack_trace=stack_trace,
        recoverable=recoverable,
        requires_human=(job.status == JobStatus.FAILED.value),
    )
    await db.flush()
    return job


async def recover_expired_leases(db: AsyncSession) -> List[UUID]:
    """Find running jobs whose lease expired (worker crashed) and requeue them safely."""
    now = datetime.now(timezone.utc)
    stmt = select(Job).where(
        Job.status.in_([JobStatus.RUNNING.value, JobStatus.LOCKED.value]),
        Job.locked_until.is_not(None),
        Job.locked_until < now,
    )
    expired = (await db.execute(stmt)).scalars().all()
    recovered_ids: List[UUID] = []
    for job in expired:
        job.locked_until = None
        job.worker_id = None
        if job.attempt_count < job.max_attempts:
            job.status = JobStatus.RETRYING.value
            job.next_retry_at = now + timedelta(seconds=15)
        else:
            job.status = JobStatus.FAILED.value
            job.error_code = ErrorCategory.GENERATION_TIMEOUT.value
            job.error_message = "Worker lease expired repeatedly"
        recovered_ids.append(job.id)
    await db.flush()
    return recovered_ids
