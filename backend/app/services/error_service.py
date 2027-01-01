"""Centralized error classification, exponential backoff retry policy, and recovery decisions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import redact_secrets
from app.models.enums import ErrorCategory
from app.models.models import ErrorRecord

BACKOFF_SECONDS = [30, 120, 600, 1800]  # 30s, 2m, 10m, 30m

NON_RECOVERABLE_CATEGORIES = {
    ErrorCategory.AUTHENTICATION_ERROR,
    ErrorCategory.AUTHORIZATION_ERROR,
    ErrorCategory.CREDIT_EXHAUSTED,
    ErrorCategory.PROVIDER_UI_CHANGED,
    ErrorCategory.CONFIGURATION_ERROR,
    ErrorCategory.BUDGET_BLOCKED,
    ErrorCategory.MANUAL_INTERVENTION_REQUIRED,
}


def classify_exception(exc: Exception) -> Tuple[ErrorCategory, bool, bool]:
    """Classify an exception into (category, recoverable, requires_human)."""
    msg = str(exc).lower()
    if "budget" in msg or "billable" in msg:
        return ErrorCategory.BUDGET_BLOCKED, False, True
    if "auth" in msg or "401" in msg or "403" in msg or "login" in msg:
        return ErrorCategory.AUTHENTICATION_ERROR, False, True
    if "credit" in msg or "quota" in msg or "insufficient" in msg:
        return ErrorCategory.CREDIT_EXHAUSTED, False, True
    if "rate limit" in msg or "429" in msg:
        return ErrorCategory.RATE_LIMIT_ERROR, True, False
    if "timeout" in msg or "timed out" in msg:
        return ErrorCategory.GENERATION_TIMEOUT, True, False
    if "selector" in msg or "locator" in msg:
        return ErrorCategory.PROVIDER_UI_CHANGED, False, True
    if "ffmpeg" in msg or "ffprobe" in msg:
        return ErrorCategory.VIDEO_PROCESSING_ERROR, True, False
    if "network" in msg or "connection" in msg or "dns" in msg:
        return ErrorCategory.NETWORK_ERROR, True, False
    if "disk" in msg or "space" in msg:
        return ErrorCategory.STORAGE_ERROR, False, True
    return ErrorCategory.UNKNOWN_ERROR, True, False


def compute_next_retry(attempt_count: int, max_attempts: int = 4) -> Optional[datetime]:
    """Return next retry timestamp using exponential backoff, or None if exhausted."""
    if attempt_count >= max_attempts:
        return None
    idx = min(max(attempt_count - 1, 0), len(BACKOFF_SECONDS) - 1)
    return datetime.now(timezone.utc) + timedelta(seconds=BACKOFF_SECONDS[idx])


async def record_error(
    db: AsyncSession,
    *,
    category: ErrorCategory,
    message: str,
    project_id: Optional[UUID] = None,
    job_id: Optional[UUID] = None,
    worker_id: Optional[str] = None,
    error_code: Optional[str] = None,
    stack_trace: Optional[str] = None,
    recoverable: Optional[bool] = None,
    requires_human: Optional[bool] = None,
) -> ErrorRecord:
    """Persist a sanitized error record."""
    if recoverable is None:
        recoverable = category not in NON_RECOVERABLE_CATEGORIES
    if requires_human is None:
        requires_human = category in NON_RECOVERABLE_CATEGORIES

    err = ErrorRecord(
        project_id=project_id,
        job_id=job_id,
        worker_id=worker_id,
        error_category=category.value,
        error_code=error_code,
        message=redact_secrets(message),
        stack_trace_reference=redact_secrets(stack_trace or "")[:4000] if stack_trace else None,
        recoverable=recoverable,
        requires_human=requires_human,
    )
    db.add(err)
    await db.flush()
    return err
