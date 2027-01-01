"""Provider router, scoring model, circuit breaker, and credit tracking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.enums import CircuitState, ProviderHealth
from app.models.models import CreditRecord, Provider


def score_provider(
    provider: Provider,
    *,
    requested_duration: int = 5,
    requested_aspect_ratio: str = "9:16",
    require_audio: bool = False,
) -> float:
    """Compute weighted provider suitability score (0.0 to 1.0)."""
    health_map = {
        ProviderHealth.HEALTHY.value: 1.0,
        ProviderHealth.DEGRADED.value: 0.5,
    }
    health_score = health_map.get(provider.health_status, 0.0)

    compat = 0.0
    if requested_aspect_ratio in (provider.supported_aspect_ratios or []):
        compat += 0.5
    if requested_duration in (provider.supported_durations or []):
        compat += 0.4
    elif provider.supported_durations:
        compat += 0.2
    if not require_audio or provider.supports_native_audio:
        compat += 0.1

    availability_score = 1.0 if provider.circuit_state == CircuitState.CLOSED.value else 0.5
    reliability_score = max(0.0, 1.0 - (provider.failure_count * 0.15))
    speed_score = max(0.1, min(1.0, 60.0 / max(provider.estimated_generation_time, 10)))
    cost_score = 1.0 if not provider.is_paid else 0.2

    return round(
        health_score * 0.25
        + compat * 0.25
        + availability_score * 0.20
        + reliability_score * 0.15
        + speed_score * 0.10
        + cost_score * 0.05,
        4,
    )


async def select_best_provider(
    db: AsyncSession,
    *,
    requested_duration: int = 5,
    requested_aspect_ratio: str = "9:16",
    require_audio: bool = False,
    exclude_ids: Optional[List[UUID]] = None,
) -> Optional[Tuple[Provider, float]]:
    """Select the highest-scoring eligible provider, respecting budget & auth guards."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    providers = (await db.execute(select(Provider).where(Provider.enabled.is_(True)))).scalars().all()

    eligible: List[Tuple[Provider, float]] = []
    for p in providers:
        if exclude_ids and p.id in exclude_ids:
            continue
        if p.is_paid and not settings.ALLOW_PAID_SERVICES:
            continue
        if p.health_status in {
            ProviderHealth.DISABLED.value,
            ProviderHealth.AUTH_REQUIRED.value,
            ProviderHealth.UNAVAILABLE.value,
        }:
            continue
        if p.cooldown_until and p.cooldown_until > now:
            continue
        if p.circuit_state == CircuitState.OPEN.value:
            continue
        if p.supports_browser_automation and not p.automation_permission_verified:
            continue

        sc = score_provider(
            p,
            requested_duration=requested_duration,
            requested_aspect_ratio=requested_aspect_ratio,
            require_audio=require_audio,
        )
        eligible.append((p, sc))

    if not eligible:
        return None
    eligible.sort(key=lambda item: (item[1], -item[0].priority), reverse=True)
    return eligible[0]


async def record_provider_success(db: AsyncSession, provider: Provider) -> None:
    now = datetime.now(timezone.utc)
    provider.failure_count = 0
    provider.last_success_at = now
    provider.cooldown_until = None
    provider.health_status = ProviderHealth.HEALTHY.value
    provider.circuit_state = CircuitState.CLOSED.value
    await db.flush()


async def record_provider_failure(
    db: AsyncSession,
    provider: Provider,
    *,
    auth_required: bool = False,
    cooldown_minutes: int = 15,
    failure_threshold: int = 3,
) -> None:
    now = datetime.now(timezone.utc)
    provider.failure_count += 1
    provider.last_failure_at = now

    if auth_required:
        provider.health_status = ProviderHealth.AUTH_REQUIRED.value
        provider.circuit_state = CircuitState.OPEN.value
    elif provider.failure_count >= failure_threshold:
        provider.health_status = ProviderHealth.COOLDOWN.value
        provider.circuit_state = CircuitState.OPEN.value
        provider.cooldown_until = now + timedelta(minutes=cooldown_minutes)
    else:
        provider.health_status = ProviderHealth.DEGRADED.value
    await db.flush()


async def update_credit_record(
    db: AsyncSession,
    provider_id: UUID,
    *,
    observed_balance: Optional[float] = None,
    estimated_balance: Optional[float] = None,
    credit_unit: str = "credits",
    credit_source: str = "unknown",
    confidence: float = 0.0,
    reset_at: Optional[datetime] = None,
    notes: Optional[str] = None,
) -> CreditRecord:
    """Update or create a credit tracking record without fabricating unknown balances."""
    rec = (
        await db.execute(select(CreditRecord).where(CreditRecord.provider_id == provider_id))
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if rec is None:
        rec = CreditRecord(
            provider_id=provider_id,
            observed_balance=observed_balance,
            estimated_balance=estimated_balance,
            credit_unit=credit_unit,
            credit_source=credit_source,
            last_checked_at=now,
            reset_at=reset_at,
            confidence=confidence,
            notes=notes,
        )
        db.add(rec)
    else:
        rec.observed_balance = observed_balance
        rec.estimated_balance = estimated_balance
        rec.credit_unit = credit_unit
        rec.credit_source = credit_source
        rec.last_checked_at = now
        rec.reset_at = reset_at
        rec.confidence = confidence
        rec.notes = notes
    await db.flush()
    return rec
