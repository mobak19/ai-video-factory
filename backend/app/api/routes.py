"""REST API v1 routes for Autonomous AI YouTube Video Factory."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, UploadFile, File, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import require_internal_or_admin, verify_hmac_signature
from app.database.session import get_db
from app.models.enums import IdeaStatus, JobType, ProjectState, SystemMode
from app.models.models import (
    Asset,
    Checkpoint,
    CreditRecord,
    ErrorRecord,
    Job,
    Project,
    Provider,
    PublishingRecord,
    Scene,
    VideoIdea,
)
from app.schemas.schemas import (
    IdeaCreate,
    IdeaGenerateRequest,
    IdeaImportRequest,
    IdeaOut,
    IdeaUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    ProviderUpdate,
    SceneOut,
    SceneUpdate,
    SystemSettingsPatch,
)
from app.services.idea_service import import_ideas, parse_ideas_csv, reserve_next_idea
from app.services.job_service import enqueue_job
from app.services.state_machine import InvalidStateTransitionError, transition_project_state
from app.services.system_service import (
    generate_daily_report,
    get_local_disk_stats,
    get_operational_settings,
    get_system_mode,
    set_system_mode,
    update_operational_settings,
)

router = APIRouter(prefix="/api/v1")


# =============================================================================
# Health
# =============================================================================
@router.get("/health")
async def health(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    mode = await get_system_mode(db) if db_ok else SystemMode.STOPPED
    return {
        "status": "healthy" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "system_mode": mode.value,
        "disk": get_local_disk_stats(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/live")
async def health_live() -> Dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)) -> Dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}


# =============================================================================
# Projects
# =============================================================================
@router.get("/projects", response_model=List[ProjectOut])
async def list_projects(
    status_filter: Optional[str] = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    stmt = select(Project).order_by(Project.created_at.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    return (await db.execute(stmt)).scalars().all()


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
):
    idea = None
    if body.idea_id:
        idea = (await db.execute(select(VideoIdea).where(VideoIdea.id == body.idea_id))).scalar_one_or_none()
        if idea is None:
            raise HTTPException(status_code=404, detail="Idea not found")
        if idea.status != IdeaStatus.AVAILABLE.value:
            raise HTTPException(status_code=409, detail=f"Idea is not available ({idea.status})")
        idea.status = IdeaStatus.RESERVED.value
        idea.selected_at = datetime.now(timezone.utc)
    else:
        idea = await reserve_next_idea(db)

    name = body.project_name or (idea.topic[:120] if idea else f"Video Project {datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}")
    project = Project(
        idea_id=idea.id if idea else None,
        project_name=name,
        status=ProjectState.CREATED.value,
        current_stage=ProjectState.CREATED.value,
        target_duration=body.target_duration,
        aspect_ratio=body.aspect_ratio,
        language=body.language,
        voice_profile=body.voice_profile,
        style_profile=body.style_profile,
        audio_mode=body.audio_mode,
        priority=body.priority,
    )
    db.add(project)
    await db.flush()

    if idea is not None:
        await transition_project_state(
            db, project, ProjectState.TOPIC_RESERVED, actor=actor, checkpoint_name="topic_reserved", payload={"idea_id": str(idea.id)}
        )

    await db.commit()
    await db.refresh(project)
    return project


@router.get("/projects/{project_id}")
async def get_project_detail(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    scenes = (await db.execute(select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_number))).scalars().all()
    checkpoints = (await db.execute(select(Checkpoint).where(Checkpoint.project_id == project_id).order_by(Checkpoint.completed_at))).scalars().all()
    errors = (await db.execute(select(ErrorRecord).where(ErrorRecord.project_id == project_id).order_by(ErrorRecord.created_at.desc()))).scalars().all()
    pub = (await db.execute(select(PublishingRecord).where(PublishingRecord.project_id == project_id))).scalar_one_or_none()
    assets = (await db.execute(select(Asset).where(Asset.project_id == project_id))).scalars().all()
    return {
        "project": ProjectOut.model_validate(project),
        "script_text": project.script_text,
        "script_data": project.script_data,
        "continuity_data": project.continuity_data,
        "quality_report": project.quality_report,
        "scenes": [SceneOut.model_validate(s) for s in scenes],
        "checkpoints": [{"id": str(c.id), "stage": c.stage, "name": c.checkpoint_name, "completed_at": c.completed_at.isoformat()} for c in checkpoints],
        "errors": [{"id": str(e.id), "category": e.error_category, "message": e.message, "resolved": e.resolved, "created_at": e.created_at.isoformat()} for e in errors],
        "publishing": {
            "status": pub.publication_status,
            "visibility": pub.visibility,
            "title": pub.title,
            "platform_video_id": pub.platform_video_id,
            "platform_url": pub.platform_url,
        } if pub else None,
        "assets": [{"id": str(a.id), "type": a.asset_type, "local_path": a.local_path, "drive_file_id": a.drive_file_id, "size": a.file_size} for a in assets],
    }


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: UUID,
    body: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(project, k, v)
    await db.commit()
    await db.refresh(project)
    return project


@router.post("/projects/{project_id}/start")
async def start_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    mode = await get_system_mode(db)
    if mode != SystemMode.RUNNING:
        raise HTTPException(status_code=409, detail=f"System mode is {mode.value}; cannot start new project")
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        if project.status == ProjectState.CREATED.value:
            await transition_project_state(db, project, ProjectState.TOPIC_RESERVED, actor=actor)
        await transition_project_state(db, project, ProjectState.SCRIPT_GENERATING, actor=actor)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    job = await enqueue_job(
        db,
        job_type=JobType.GENERATE_SCRIPT,
        project_id=project.id,
        idempotency_key=f"project:{project.id}:generate_script",
    )
    await db.commit()
    return {"project_id": str(project.id), "status": project.status, "job_id": str(job.id)}


@router.post("/projects/{project_id}/pause")
async def pause_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await transition_project_state(db, project, ProjectState.PAUSED, actor=actor)
    await db.commit()
    return {"project_id": str(project.id), "status": project.status}


@router.post("/projects/{project_id}/resume")
async def resume_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    target = ProjectState(project.previous_stage or ProjectState.SCRIPT_GENERATING.value)
    await transition_project_state(db, project, target, actor=actor, checkpoint_name="project_resumed")
    await db.commit()
    return {"project_id": str(project.id), "status": project.status}


@router.post("/projects/{project_id}/retry")
async def retry_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await transition_project_state(db, project, ProjectState.RETRYING, actor=actor)
    await db.commit()
    return {"project_id": str(project.id), "status": project.status}


@router.post("/projects/{project_id}/skip")
async def skip_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await transition_project_state(db, project, ProjectState.CANCELLED, actor=actor, checkpoint_name="project_skipped")
    if project.idea_id:
        idea = (await db.execute(select(VideoIdea).where(VideoIdea.id == project.idea_id))).scalar_one_or_none()
        if idea:
            idea.status = IdeaStatus.SKIPPED.value
    await db.commit()
    return {"project_id": str(project.id), "status": project.status}


@router.post("/projects/{project_id}/approve")
async def approve_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await transition_project_state(db, project, ProjectState.READY_TO_PUBLISH, actor=actor, checkpoint_name="manual_approval")
    await db.commit()
    return {"project_id": str(project.id), "status": project.status}


@router.post("/projects/{project_id}/publish")
async def publish_project(
    project_id: UUID,
    confirm_public: bool = False,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    cfg = get_settings()
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if cfg.YOUTUBE_VISIBILITY == "PUBLIC" and not confirm_public:
        raise HTTPException(status_code=400, detail="Public publishing requires confirm_public=true")

    job = await enqueue_job(
        db,
        job_type=JobType.PUBLISH_YOUTUBE,
        project_id=project.id,
        idempotency_key=f"project:{project.id}:publish_youtube",
        input_payload={"visibility": cfg.YOUTUBE_VISIBILITY, "actor": actor},
    )
    await db.commit()
    return {"project_id": str(project.id), "job_id": str(job.id), "visibility": cfg.YOUTUBE_VISIBILITY}


# =============================================================================
# Scenes
# =============================================================================
@router.get("/projects/{project_id}/scenes", response_model=List[SceneOut])
async def list_project_scenes(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    return (
        await db.execute(select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_number))
    ).scalars().all()


@router.get("/scenes/{scene_id}", response_model=SceneOut)
async def get_scene(scene_id: UUID, db: AsyncSession = Depends(get_db), _: str = Depends(require_internal_or_admin)):
    scene = (await db.execute(select(Scene).where(Scene.id == scene_id))).scalar_one_or_none()
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return scene


@router.patch("/scenes/{scene_id}", response_model=SceneOut)
async def update_scene(
    scene_id: UUID,
    body: SceneUpdate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    scene = (await db.execute(select(Scene).where(Scene.id == scene_id))).scalar_one_or_none()
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(scene, k, v)
    await db.commit()
    await db.refresh(scene)
    return scene


@router.post("/scenes/{scene_id}/regenerate")
async def regenerate_scene(
    scene_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    scene = (await db.execute(select(Scene).where(Scene.id == scene_id))).scalar_one_or_none()
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    scene.retry_count += 1
    job = await enqueue_job(
        db,
        job_type=JobType.GENERATE_SCENE_VIDEO,
        project_id=scene.project_id,
        scene_id=scene.id,
        idempotency_key=f"scene:{scene.id}:regen:{scene.retry_count}",
    )
    await db.commit()
    return {"scene_id": str(scene.id), "job_id": str(job.id), "retry_count": scene.retry_count}


# =============================================================================
# Ideas
# =============================================================================
@router.get("/ideas", response_model=List[IdeaOut])
async def list_ideas(
    status_filter: Optional[str] = None,
    category: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    stmt = select(VideoIdea).order_by(VideoIdea.priority.desc(), VideoIdea.created_at.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(VideoIdea.status == status_filter)
    if category:
        stmt = stmt.where(VideoIdea.category == category)
    if q:
        stmt = stmt.where(VideoIdea.topic.ilike(f"%{q}%"))
    return (await db.execute(stmt)).scalars().all()


@router.post("/ideas")
async def create_idea(
    body: IdeaCreate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    res = await import_ideas(db, [body])
    await db.commit()
    return res


@router.patch("/ideas/{idea_id}", response_model=IdeaOut)
async def update_idea(
    idea_id: UUID,
    body: IdeaUpdate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
):
    idea = (await db.execute(select(VideoIdea).where(VideoIdea.id == idea_id))).scalar_one_or_none()
    if idea is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(idea, k, v)
    await db.commit()
    await db.refresh(idea)
    return idea


@router.post("/ideas/import")
async def bulk_import_ideas(
    body: IdeaImportRequest,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, int]:
    res = await import_ideas(db, body.ideas)
    await db.commit()
    return res


@router.post("/ideas/import-csv")
async def bulk_import_ideas_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, int]:
    content = (await file.read()).decode("utf-8")
    parsed = parse_ideas_csv(content)
    res = await import_ideas(db, parsed)
    await db.commit()
    return res


@router.post("/ideas/generate")
async def generate_ideas_batch(
    body: IdeaGenerateRequest,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    from workers.text_worker.idea_generator import generate_idea_batch

    generated = await generate_idea_batch(body.categories, body.count_per_category)
    res = await import_ideas(db, generated)
    await db.commit()
    return {"generated": len(generated), **res}


# =============================================================================
# Providers & Credits
# =============================================================================
@router.get("/providers")
async def list_providers(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> List[Dict[str, Any]]:
    providers = (await db.execute(select(Provider).order_by(Provider.priority.asc()))).scalars().all()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "provider_type": p.provider_type,
            "adapter_name": p.adapter_name,
            "enabled": p.enabled,
            "priority": p.priority,
            "health_status": p.health_status,
            "circuit_state": p.circuit_state,
            "supports_browser_automation": p.supports_browser_automation,
            "automation_permission_verified": p.automation_permission_verified,
            "supports_native_audio": p.supports_native_audio,
            "is_paid": p.is_paid,
            "failure_count": p.failure_count,
        }
        for p in providers
    ]


@router.patch("/providers/{provider_id}")
async def update_provider(
    provider_id: UUID,
    body: ProviderUpdate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    p = (await db.execute(select(Provider).where(Provider.id == provider_id))).scalar_one_or_none()
    if p is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    await db.commit()
    return {"id": str(p.id), "enabled": p.enabled, "priority": p.priority}


@router.get("/providers/{provider_id}/credits")
async def get_provider_credits(
    provider_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    rec = (await db.execute(select(CreditRecord).where(CreditRecord.provider_id == provider_id))).scalar_one_or_none()
    if rec is None:
        return {"provider_id": str(provider_id), "balance": None, "balance_type": "unknown", "confidence": 0.0}
    return {
        "provider_id": str(provider_id),
        "observed_balance": rec.observed_balance,
        "estimated_balance": rec.estimated_balance,
        "unit": rec.credit_unit,
        "balance_type": rec.credit_source,
        "last_checked_at": rec.last_checked_at.isoformat() if rec.last_checked_at else None,
        "reset_at": rec.reset_at.isoformat() if rec.reset_at else None,
        "confidence": rec.confidence,
    }


# =============================================================================
# System, Reports & Errors
# =============================================================================
@router.get("/system/status")
async def system_status(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    return await generate_daily_report(db)


@router.post("/system/pause")
async def system_pause(
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, str]:
    mode = await set_system_mode(db, SystemMode.PAUSED, actor=actor, reason="API pause request")
    await db.commit()
    return {"system_mode": mode.value}


@router.post("/system/resume")
async def system_resume(
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, str]:
    mode = await set_system_mode(db, SystemMode.RUNNING, actor=actor, reason="API resume request")
    await db.commit()
    return {"system_mode": mode.value}


@router.post("/system/stop")
async def system_stop(
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, str]:
    mode = await set_system_mode(db, SystemMode.STOPPING, actor=actor, reason="API graceful stop request")
    await db.commit()
    return {"system_mode": mode.value}


@router.get("/system/settings")
async def system_settings_get(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    return await get_operational_settings(db)


@router.patch("/system/settings")
async def system_settings_patch(
    body: SystemSettingsPatch,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    updated = await update_operational_settings(db, body.settings, actor=actor)
    await db.commit()
    return updated


@router.get("/reports/daily")
async def reports_daily(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> Dict[str, Any]:
    return await generate_daily_report(db)


@router.get("/errors")
async def list_errors(
    unresolved_only: bool = True,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_internal_or_admin),
) -> List[Dict[str, Any]]:
    stmt = select(ErrorRecord).order_by(ErrorRecord.created_at.desc()).limit(limit)
    if unresolved_only:
        stmt = stmt.where(ErrorRecord.resolved.is_(False))
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(e.id),
            "project_id": str(e.project_id) if e.project_id else None,
            "category": e.error_category,
            "message": e.message,
            "recoverable": e.recoverable,
            "requires_human": e.requires_human,
            "resolved": e.resolved,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


# =============================================================================
# Webhooks (for FlowStack & external worker callbacks)
# =============================================================================
@router.post("/webhooks/automation")
async def webhook_automation(
    request: Request,
    x_webhook_signature: Optional[str] = Header(default=None),
    x_internal_api_key: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    cfg = get_settings()
    raw_body = await request.body()
    # Accept either valid HMAC signature or internal API key
    if not (
        (x_internal_api_key and x_internal_api_key == cfg.INTERNAL_API_KEY)
        or (x_webhook_signature and verify_hmac_signature(raw_body, x_webhook_signature, cfg.WEBHOOK_SECRET))
        or getattr(request.app.state, "disable_auth_for_tests", False)
    ):
        raise HTTPException(status_code=401, detail="Invalid webhook signature or API key")

    payload = await request.json()
    event = payload.get("event", "unknown")
    project_id = payload.get("project_id")
    idempotency_key = payload.get("idempotency_key") or f"webhook:{event}:{project_id or uuid.uuid4()}"

    job = await enqueue_job(
        db,
        job_type=JobType(payload.get("job_type", JobType.GENERATE_SCRIPT.value)),
        project_id=UUID(project_id) if project_id else None,
        idempotency_key=idempotency_key,
        input_payload=payload,
    )
    await db.commit()
    return {"accepted": True, "event": event, "job_id": str(job.id)}
