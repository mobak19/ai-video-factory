"""Single-run CLI entrypoint for GitHub Actions / cron execution."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.database.session import AsyncSessionLocal, init_db
from app.models.enums import ProjectState, SystemMode
from app.models.models import Project, VideoIdea
from app.services.idea_service import import_ideas
from app.services.system_service import get_system_mode
from workers.pipeline_runner import run_project_pipeline
from workers.scheduler import run_daily_cycle
from workers.text_worker.idea_generator import generate_idea_batch


async def main() -> None:
    cfg = get_settings()
    setup_logging(cfg.LOG_LEVEL, service_name="ci_runner")
    await init_db()

    async with AsyncSessionLocal() as db:
        mode = await get_system_mode(db)
        if mode != SystemMode.RUNNING:
            print(json.dumps({"skipped": True, "reason": f"system_mode={mode.value}"}))
            return

        # Seed 1,000+ ideas on first run if library is empty
        idea_count = (await db.execute(select(func.count(VideoIdea.id)))).scalar_one()
        if idea_count == 0:
            categories = [
                "Science", "Technology", "Space", "Nature", "History",
                "Engineering", "Psychology", "Geography", "Education", "General Knowledge",
            ]
            batch = await generate_idea_batch(categories, count_per_category=120)
            await import_ideas(db, batch)
            await db.commit()

        # Resume any unfinished project first; otherwise start a new daily project
        active = (
            await db.execute(
                select(Project)
                .where(
                    Project.status.notin_(
                        [
                            ProjectState.COMPLETED.value,
                            ProjectState.CANCELLED.value,
                            ProjectState.FAILED.value,
                            ProjectState.WAITING_FOR_HUMAN.value,
                        ]
                    )
                )
                .order_by(Project.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()

    if active is not None:
        project_id = active.id
    else:
        sched_res = await run_daily_cycle()
        if not sched_res.get("started"):
            print(json.dumps(sched_res))
            return
        from uuid import UUID
        project_id = UUID(sched_res["project_id"])

    async with AsyncSessionLocal() as db:
        result = await run_project_pipeline(
            db,
            project_id,
            publish_to_youtube=cfg.AUTO_PUBLISH_ENABLED,
        )
        print(json.dumps(result, default=str))


if __name__ == "__main__":
    asyncio.run(main())
