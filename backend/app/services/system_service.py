"""System control mode, settings management, disk monitoring, and daily reporting."""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.enums import JobStatus, ProjectState, SystemMode
from app.models.models import (
    AuditLog,
    CreditRecord,
    ErrorRecord,
    Job,
    Project,
    Provider,
    PublishingRecord,
    SystemSetting,
)

SYSTEM_MODE_KEY = "system_mode"


async def get_system_mode(db: AsyncSession) -> SystemMode:
    row = (await db.execute(select(SystemSetting).where(SystemSetting.key == SYSTEM_MODE_KEY))).scalar_one_or_none()
    if row and isinstance(row.value, dict) and "mode" in row.value:
        try:
            return SystemMode(row.value["mode"])
        except ValueError:
            pass
    return SystemMode.RUNNING


async def set_system_mode(db: AsyncSession, mode: SystemMode, actor: str = "system", reason: str = "") -> SystemMode:
    now = datetime.now(timezone.utc)
    row = (await db.execute(select(SystemSetting).where(SystemSetting.key == SYSTEM_MODE_KEY))).scalar_one_or_none()
    payload = {"mode": mode.value, "updated_at": now.isoformat(), "reason": reason}
    if row is None:
        row = SystemSetting(key=SYSTEM_MODE_KEY, value=payload, description="Global system execution mode")
        db.add(row)
    else:
        row.value = payload
        row.updated_at = now

    db.add(
        AuditLog(
            actor=actor,
            action=f"system.mode.{mode.value.lower()}",
            entity_type="system",
            entity_id=SYSTEM_MODE_KEY,
            details={"mode": mode.value, "reason": reason},
        )
    )
    await db.flush()
    return mode


async def get_operational_settings(db: AsyncSession) -> Dict[str, Any]:
    """Return merged non-secret operational settings obeying precedence."""
    cfg = get_settings()
    base: Dict[str, Any] = {
        "timezone": cfg.TIMEZONE,
        "daily_video_target": cfg.DAILY_VIDEO_TARGET,
        "schedule_time": cfg.SCHEDULE_TIME,
        "target_video_duration": cfg.TARGET_VIDEO_DURATION,
        "min_video_duration": cfg.MIN_VIDEO_DURATION,
        "max_video_duration": cfg.MAX_VIDEO_DURATION,
        "video_width": cfg.VIDEO_WIDTH,
        "video_height": cfg.VIDEO_HEIGHT,
        "video_fps": cfg.VIDEO_FPS,
        "auto_publish_min_score": cfg.AUTO_PUBLISH_MIN_SCORE,
        "review_min_score": cfg.REVIEW_MIN_SCORE,
        "auto_publish_enabled": cfg.AUTO_PUBLISH_ENABLED,
        "youtube_visibility": cfg.YOUTUBE_VISIBILITY,
        "max_concurrent_projects": cfg.MAX_CONCURRENT_PROJECTS,
        "max_concurrent_generations": cfg.MAX_CONCURRENT_GENERATIONS,
        # Environment-locked restrictions (cannot be overridden)
        "allow_paid_services": cfg.ALLOW_PAID_SERVICES,
        "monthly_budget_usd": cfg.MONTHLY_BUDGET_USD,
        "stop_on_billable_usage": cfg.STOP_ON_BILLABLE_USAGE,
    }
    rows = (await db.execute(select(SystemSetting))).scalars().all()
    for r in rows:
        if r.key in {"allow_paid_services", "monthly_budget_usd", "stop_on_billable_usage"}:
            continue  # Env restrictions cannot be overridden by DB
        if isinstance(r.value, dict) and "val" in r.value:
            base[r.key] = r.value["val"]
    return base


async def update_operational_settings(db: AsyncSession, updates: Dict[str, Any], actor: str = "admin") -> Dict[str, Any]:
    """Update non-secret DB settings while enforcing environment budget restrictions."""
    protected = {"allow_paid_services", "monthly_budget_usd", "stop_on_billable_usage"}
    for k, v in updates.items():
        if k in protected:
            continue
        row = (await db.execute(select(SystemSetting).where(SystemSetting.key == k))).scalar_one_or_none()
        if row is None:
            db.add(SystemSetting(key=k, value={"val": v}))
        else:
            row.value = {"val": v}
    db.add(
        AuditLog(
            actor=actor,
            action="system.settings_updated",
            entity_type="system",
            details={"keys": [k for k in updates.keys() if k not in protected]},
        )
    )
    await db.flush()
    return await get_operational_settings(db)


def get_local_disk_stats() -> Dict[str, Any]:
    """Return local disk usage statistics for DATA_DIR."""
    cfg = get_settings()
    usage = shutil.disk_usage(cfg.data_path)
    used_pct = round((usage.used / usage.total) * 100, 2) if usage.total else 0.0
    return {
        "path": str(cfg.data_path),
        "total_gb": round(usage.total / (1024**3), 2),
        "used_gb": round(usage.used / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
        "used_percent": used_pct,
        "warning": used_pct >= cfg.LOCAL_DISK_WARNING_PERCENT,
        "critical": used_pct >= cfg.LOCAL_DISK_CRITICAL_PERCENT,
    }


async def generate_daily_report(db: AsyncSession) -> Dict[str, Any]:
    """Generate a factual daily report from real database records."""
    cfg = get_settings()
    tz = ZoneInfo(cfg.TIMEZONE)
    now_local = datetime.now(tz)
    start_of_day_utc = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    mode = await get_system_mode(db)

    projects_started = (
        await db.execute(select(func.count(Project.id)).where(Project.created_at >= start_of_day_utc))
    ).scalar_one()
    projects_completed = (
        await db.execute(
            select(func.count(Project.id)).where(
                Project.completed_at >= start_of_day_utc,
                Project.status == ProjectState.COMPLETED.value,
            )
        )
    ).scalar_one()
    videos_published = (
        await db.execute(
            select(func.count(PublishingRecord.id)).where(
                PublishingRecord.published_at >= start_of_day_utc,
                PublishingRecord.publication_status == "PUBLISHED",
            )
        )
    ).scalar_one()
    unresolved_errors = (
        await db.execute(select(func.count(ErrorRecord.id)).where(ErrorRecord.resolved.is_(False)))
    ).scalar_one()
    queued_jobs = (
        await db.execute(select(func.count(Job.id)).where(Job.status.in_([JobStatus.PENDING.value, JobStatus.RETRYING.value])))
    ).scalar_one()

    providers = (await db.execute(select(Provider))).scalars().all()
    provider_summary = [
        {"name": p.name, "health": p.health_status, "enabled": p.enabled, "circuit": p.circuit_state}
        for p in providers
    ]

    credits = (await db.execute(select(CreditRecord))).scalars().all()
    credit_summary = [
        {
            "provider_id": str(c.provider_id),
            "observed_balance": c.observed_balance,
            "estimated_balance": c.estimated_balance,
            "unit": c.credit_unit,
            "source": c.credit_source,
        }
        for c in credits
    ]

    next_run = now_local.replace(
        hour=int(cfg.SCHEDULE_TIME.split(":")[0]),
        minute=int(cfg.SCHEDULE_TIME.split(":")[1]),
        second=0,
        microsecond=0,
    )
    if next_run <= now_local:
        next_run = next_run + timedelta(days=1)

    return {
        "date": now_local.strftime("%Y-%m-%d"),
        "timezone": cfg.TIMEZONE,
        "system_mode": mode.value,
        "projects_started": projects_started,
        "projects_completed": projects_completed,
        "videos_published": videos_published,
        "queued_jobs": queued_jobs,
        "unresolved_errors": unresolved_errors,
        "providers": provider_summary,
        "credits": credit_summary,
        "disk": get_local_disk_stats(),
        "budget": {
            "monthly_budget_usd": cfg.MONTHLY_BUDGET_USD,
            "allow_paid_services": cfg.ALLOW_PAID_SERVICES,
        },
        "next_scheduled_run": next_run.isoformat(),
    }
