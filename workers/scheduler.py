"""Daily scheduler and pre-flight checker using APScheduler with Africa/Cairo DST support."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.models.enums import IdeaStatus, JobType, ProjectState, SystemMode
from app.models.models import Project, VideoIdea
from app.services.idea_service import reserve_next_idea
from app.services.job_service import enqueue_job
from app.services.state_machine import transition_project_state
from app.services.system_service import get_local_disk_stats, get_system_mode

logger = logging.getLogger(__name__)


async def run_daily_cycle() -> dict:
    """Execute one scheduled daily video creation cycle after pre-flight checks."""
    cfg = get_settings()
    async with AsyncSessionLocal() as db:
        mode = await get_system_mode(db)
        if mode != SystemMode.RUNNING:
            logger.info("Scheduler skipped: system mode is %s", mode.value)
            return {"started": False, "reason": f"system_mode={mode.value}"}

        disk = get_local_disk_stats()
        if disk["critical"]:
            logger.error("Scheduler blocked: disk usage critical (%.1f%%)", disk["used_percent"])
            return {"started": False, "reason": "disk_critical"}

        active_count = (
            await db.execute(
                select(func.count(Project.id)).where(
                    Project.status.notin_(
                        [
                            ProjectState.COMPLETED.value,
                            ProjectState.CANCELLED.value,
                            ProjectState.FAILED.value,
                        ]
                    )
                )
            )
        ).scalar_one()
        if active_count >= cfg.MAX_CONCURRENT_PROJECTS:
            logger.info("Scheduler skipped: %d active project(s) already running", active_count)
            return {"started": False, "reason": "max_concurrent_projects_reached"}

        idea = await reserve_next_idea(db)
        if idea is None:
            logger.warning("Scheduler skipped: no available video ideas in library")
            return {"started": False, "reason": "no_available_ideas"}

        project = Project(
            idea_id=idea.id,
            project_name=idea.topic[:120],
            target_duration=cfg.TARGET_VIDEO_DURATION,
            aspect_ratio="9:16",
        )
        db.add(project)
        await db.flush()

        await transition_project_state(
            db,
            project,
            ProjectState.TOPIC_RESERVED,
            actor="scheduler",
            checkpoint_name="scheduled_topic_reserved",
            payload={"idea_id": str(idea.id)},
        )
        await transition_project_state(
            db,
            project,
            ProjectState.SCRIPT_GENERATING,
            actor="scheduler",
        )
        job = await enqueue_job(
            db,
            job_type=JobType.GENERATE_SCRIPT,
            project_id=project.id,
            idempotency_key=f"project:{project.id}:generate_script",
        )
        await db.commit()
        logger.info("Scheduled project %s started (job %s)", project.id, job.id)
        return {"started": True, "project_id": str(project.id), "job_id": str(job.id)}


def start_scheduler() -> AsyncIOScheduler:
    cfg = get_settings()
    hour, minute = [int(x) for x in cfg.SCHEDULE_TIME.split(":", 1)]
    tz = ZoneInfo(cfg.TIMEZONE)
    scheduler = AsyncIOScheduler(timezone=tz)
    scheduler.add_job(
        run_daily_cycle,
        CronTrigger(hour=hour, minute=minute, timezone=tz),
        id="daily_video_factory",
        replace_existing=True,
    )
    scheduler.start()
    return scheduler


if __name__ == "__main__":
    async def _main():
        sched = start_scheduler()
        logger.info("Scheduler running for %s (%s)", get_settings().SCHEDULE_TIME, get_settings().TIMEZONE)
        try:
            while True:
                await asyncio.sleep(60)
        except (KeyboardInterrupt, SystemExit):
            sched.shutdown()

    asyncio.run(_main())
