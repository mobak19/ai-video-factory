"""End-to-end checkpointed video production pipeline runner."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.enums import IdeaStatus, ProjectState, PublicationStatus, SceneStatus
from app.models.models import Asset, Project, PublishingRecord, Scene, VideoIdea
from app.services.idea_service import reserve_next_idea
from app.services.state_machine import transition_project_state
from providers.tts.adapter import get_tts_provider
from providers.video.base import VideoProvider
from providers.video.mock_provider import MockVideoProvider
from workers.publishing_worker.youtube_client import YouTubeClientBase, get_youtube_client
from workers.storage_worker.drive_client import DriveClientBase, get_drive_client
from workers.telegram_bot import send_telegram_message
from workers.text_worker.service import generate_and_validate_script, generate_metadata, plan_scenes
from workers.video_worker.inspector import score_final_video
from workers.video_worker.processor import (
    concatenate_clips,
    generate_srt,
    mux_audio_and_captions,
    normalize_clip,
    sha256_file,
)
from workers.video_worker.thumbnail import generate_thumbnail

logger = logging.getLogger(__name__)


async def run_project_pipeline(
    db: AsyncSession,
    project_id: UUID,
    *,
    video_provider: Optional[VideoProvider] = None,
    drive_client: Optional[DriveClientBase] = None,
    youtube_client: Optional[YouTubeClientBase] = None,
    publish_to_youtube: bool = False,
) -> Dict[str, Any]:
    """Execute or resume a project from its last successful checkpoint."""
    cfg = get_settings()
    project = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one()
    work_dir = cfg.data_path / "projects" / str(project.id)
    work_dir.mkdir(parents=True, exist_ok=True)

    video_provider = video_provider or MockVideoProvider(str(work_dir / "provider_tmp"))
    drive_client = drive_client or get_drive_client()
    youtube_client = youtube_client or get_youtube_client()

    # 1. Topic reservation
    idea = None
    if project.idea_id:
        idea = (await db.execute(select(VideoIdea).where(VideoIdea.id == project.idea_id))).scalar_one_or_none()
    if project.status == ProjectState.CREATED.value:
        if idea is None:
            idea = await reserve_next_idea(db)
            if idea:
                project.idea_id = idea.id
                project.project_name = idea.topic[:120]
        await transition_project_state(db, project, ProjectState.TOPIC_RESERVED, checkpoint_name="topic_reserved")

    topic = idea.topic if idea else project.project_name
    category = idea.category if idea else "General"

    # 2. Script generation & validation
    if project.status in {ProjectState.TOPIC_RESERVED.value, ProjectState.SCRIPT_GENERATING.value}:
        await transition_project_state(db, project, ProjectState.SCRIPT_GENERATING)
        script_res = await generate_and_validate_script(
            topic, category, target_duration=project.target_duration, language=project.language
        )
        if not script_res["valid"]:
            await transition_project_state(db, project, ProjectState.WAITING_FOR_HUMAN, payload={"errors": script_res.get("errors")})
            project.human_action_required = f"Script validation failed: {script_res.get('errors')}"
            await db.commit()
            return {"status": project.status, "errors": script_res.get("errors")}

        project.script_data = script_res["parsed"]
        project.script_text = script_res["parsed"]["full_script"]
        project.prompt_version = script_res["prompt_version"]
        await transition_project_state(db, project, ProjectState.SCRIPT_READY, checkpoint_name="script_ready")

    # 3. Scene planning (idempotent: only create if no scenes exist)
    existing_scenes = (await db.execute(select(Scene).where(Scene.project_id == project.id).order_by(Scene.scene_number))).scalars().all()
    if not existing_scenes and project.status == ProjectState.SCRIPT_READY.value:
        plan = await plan_scenes(project.script_text or "", target_duration=project.target_duration)
        parsed_plan = plan["parsed"]
        project.continuity_data = parsed_plan.get("continuity")
        for sc in parsed_plan.get("scenes", []):
            scene = Scene(
                project_id=project.id,
                scene_number=int(sc["scene_number"]),
                scene_description=sc.get("visual_description", ""),
                narration_text=sc.get("narration", ""),
                visual_prompt=sc.get("visual_prompt", sc.get("visual_description", "")),
                negative_prompt=sc.get("negative_prompt", ""),
                camera_movement=sc.get("camera_movement", "static"),
                transition=sc.get("transition", "cut"),
                continuity_notes=sc.get("continuity_notes"),
                target_duration=float(sc.get("duration_seconds", 5)),
                status=SceneStatus.PENDING.value,
            )
            db.add(scene)
        await db.flush()
        await transition_project_state(db, project, ProjectState.SCENES_PLANNED, checkpoint_name="scenes_planned")
        await transition_project_state(db, project, ProjectState.PROMPTS_READY, checkpoint_name="prompts_ready")
        await transition_project_state(db, project, ProjectState.GENERATION_QUEUED)
        existing_scenes = (await db.execute(select(Scene).where(Scene.project_id == project.id).order_by(Scene.scene_number))).scalars().all()

    # 4. Generate & normalize scenes (preserves already completed scenes!)
    if project.status in {ProjectState.GENERATION_QUEUED.value, ProjectState.GENERATING_SCENES.value}:
        await transition_project_state(db, project, ProjectState.GENERATING_SCENES)
        for scene in existing_scenes:
            if scene.status == SceneStatus.COMPLETED.value and scene.normalized_file_path and Path(scene.normalized_file_path).exists():
                continue  # Preserve completed scene!
            scene.status = SceneStatus.GENERATING.value
            sub = await video_provider.submit_generation({
                "scene_number": scene.scene_number,
                "duration_seconds": int(scene.target_duration),
                "visual_prompt": scene.visual_prompt,
                "negative_prompt": scene.negative_prompt,
            })
            scene.generation_job_id = sub["job_id"]
            raw_path = work_dir / f"project_{project.id}_scene_{scene.scene_number:03d}_raw.mp4"
            await video_provider.download_result(sub["job_id"], str(raw_path))
            norm_path = work_dir / f"project_{project.id}_scene_{scene.scene_number:03d}_norm.mp4"
            await normalize_clip(str(raw_path), str(norm_path), width=cfg.VIDEO_WIDTH, height=cfg.VIDEO_HEIGHT, fps=cfg.VIDEO_FPS, preset="ultrafast")
            scene.raw_file_path = str(raw_path)
            scene.normalized_file_path = str(norm_path)
            scene.status = SceneStatus.COMPLETED.value
            db.add(Asset(
                project_id=project.id,
                scene_id=scene.id,
                asset_type="raw_clip",
                local_path=str(raw_path),
                mime_type="video/mp4",
                file_size=raw_path.stat().st_size,
                checksum_sha256=sha256_file(str(raw_path)),
            ))
        await transition_project_state(db, project, ProjectState.SCENES_READY, checkpoint_name="all_scenes_ready")

    # 5. Audio synthesis (TTS) & Video merge + Captions
    final_video_path = work_dir / f"project_{project.id}_final.mp4"
    srt_path = work_dir / f"project_{project.id}.srt"
    thumb_path = work_dir / f"project_{project.id}_thumb.png"

    if project.status == ProjectState.SCENES_READY.value:
        await transition_project_state(db, project, ProjectState.AUDIO_PROCESSING)
        tts = get_tts_provider()
        narration_path = work_dir / f"project_{project.id}_narration.wav"
        await tts.synthesize(project.script_text or "", str(narration_path), language=project.language)
        await transition_project_state(db, project, ProjectState.VIDEO_PROCESSING, checkpoint_name="audio_ready")

        norm_clips = [s.normalized_file_path for s in existing_scenes if s.normalized_file_path]
        merged_path = work_dir / f"project_{project.id}_merged.mp4"
        await concatenate_clips(norm_clips, str(merged_path))
        generate_srt(
            [{"duration_seconds": s.target_duration, "narration": s.narration_text} for s in existing_scenes],
            str(srt_path),
        )
        export_info = await mux_audio_and_captions(
            str(merged_path),
            str(final_video_path),
            narration_audio_path=str(narration_path),
            srt_path=str(srt_path),
            burn_captions=True,
            preset="ultrafast",
        )
        project.actual_duration = export_info["duration"]
        db.add(Asset(
            project_id=project.id,
            asset_type="final_video",
            local_path=str(final_video_path),
            mime_type="video/mp4",
            file_size=export_info["file_size"],
            checksum_sha256=export_info["checksum_sha256"],
            duration=export_info["duration"],
            width=cfg.VIDEO_WIDTH,
            height=cfg.VIDEO_HEIGHT,
        ))
        await transition_project_state(db, project, ProjectState.QUALITY_CHECK, checkpoint_name="video_exported")

    # 6. Metadata, Thumbnail & Quality Check
    meta_res = await generate_metadata(project.script_text or "", project.project_name, language=project.language)
    meta = meta_res["parsed"]
    if not thumb_path.exists():
        await generate_thumbnail(str(final_video_path), str(thumb_path), title_text=meta.get("thumbnail_text", ""))

    qa = await score_final_video(
        str(final_video_path),
        expected_min_duration=float(min(cfg.MIN_VIDEO_DURATION, 15)),
        expected_max_duration=float(cfg.MAX_VIDEO_DURATION + 5),
        require_audio=True,
        metadata_present=bool(meta.get("recommended_title")),
    )
    project.quality_score = qa["score"]
    project.quality_report = qa

    # 7. Upload to Google Drive
    folders = await drive_client.ensure_project_folders(str(project.id))
    project.drive_folder_id = folders["project_root"]
    drive_final = await drive_client.upload_file(str(final_video_path), folders["07_Final"], mime_type="video/mp4")
    await drive_client.upload_file(str(thumb_path), folders["06_Thumbnails"], mime_type="image/png")

    # Create or reuse PublishingRecord
    pub = (await db.execute(select(PublishingRecord).where(PublishingRecord.project_id == project.id))).scalar_one_or_none()
    if pub is None:
        pub = PublishingRecord(
            project_id=project.id,
            platform="youtube",
            publication_status=PublicationStatus.PENDING.value,
            visibility=cfg.YOUTUBE_VISIBILITY,
            title=meta.get("recommended_title", project.project_name)[:150],
            title_candidates=meta.get("title_candidates", []),
            description=meta.get("description", ""),
            hashtags=meta.get("hashtags", ["#Shorts"]),
            keywords=meta.get("keywords", []),
            thumbnail_text=meta.get("thumbnail_text"),
            idempotency_key=f"yt:{project.id}",
        )
        db.add(pub)
        await db.flush()

    if qa["score"] >= cfg.AUTO_PUBLISH_MIN_SCORE and (cfg.AUTO_PUBLISH_ENABLED or publish_to_youtube):
        await transition_project_state(db, project, ProjectState.READY_TO_PUBLISH, checkpoint_name="qa_passed")
        await transition_project_state(db, project, ProjectState.PUBLISHING)
        yt_res = await youtube_client.upload_short(
            video_path=str(final_video_path),
            title=pub.title,
            description=pub.description,
            tags=pub.keywords,
            visibility=cfg.YOUTUBE_VISIBILITY,
        )
        pub.publication_status = PublicationStatus.PUBLISHED.value
        pub.platform_video_id = yt_res["platform_video_id"]
        pub.platform_url = yt_res["platform_url"]
        pub.published_at = datetime.now(timezone.utc)
        await transition_project_state(db, project, ProjectState.PUBLISHED, checkpoint_name="published")
        await transition_project_state(db, project, ProjectState.COMPLETED, checkpoint_name="completed")
        if idea:
            idea.status = IdeaStatus.COMPLETED.value
            idea.completed_at = datetime.now(timezone.utc)
    else:
        await transition_project_state(db, project, ProjectState.READY_FOR_REVIEW, checkpoint_name="ready_for_review")

    await send_telegram_message(
        f"Project {project.project_name} reached {project.status} (QA: {qa['score']}/100)",
        level="INFO",
    )
    await db.commit()
    return {
        "project_id": str(project.id),
        "status": project.status,
        "quality_score": qa["score"],
        "final_video_path": str(final_video_path),
        "thumbnail_path": str(thumb_path),
        "drive_file_id": drive_final["drive_file_id"],
        "youtube_url": pub.platform_url,
    }
