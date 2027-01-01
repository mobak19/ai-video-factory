"""Normalized SQLAlchemy ORM models (13 tables) with UUID PKs and TZ-aware timestamps."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import (
    AudioMode,
    CircuitState,
    IdeaStatus,
    JobStatus,
    ProjectState,
    ProviderHealth,
    PublicationStatus,
    SceneStatus,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class VideoIdea(Base):
    __tablename__ = "video_ideas"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    topic: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_topic: Mapped[str] = mapped_column(String(500), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    subcategory: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suggested_hook: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suggested_visual_style: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    target_audience: Mapped[str] = mapped_column(String(200), default="General audience")
    priority: Mapped[int] = mapped_column(Integer, default=5, index=True)
    status: Mapped[str] = mapped_column(String(32), default=IdeaStatus.AVAILABLE.value, index=True)
    estimated_difficulty: Mapped[str] = mapped_column(String(32), default="medium")
    estimated_duration: Mapped[int] = mapped_column(Integer, default=60)
    research_required: Mapped[bool] = mapped_column(Boolean, default=False)
    originality_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duplicate_risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(100), default="manual")
    tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    selected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    idea_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("video_ideas.id"), nullable=True, index=True)
    project_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default=ProjectState.CREATED.value, index=True)
    current_stage: Mapped[str] = mapped_column(String(40), default=ProjectState.CREATED.value)
    previous_stage: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    target_duration: Mapped[int] = mapped_column(Integer, default=60)
    actual_duration: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16")
    language: Mapped[str] = mapped_column(String(16), default="en")
    voice_profile: Mapped[str] = mapped_column(String(100), default="default")
    style_profile: Mapped[str] = mapped_column(String(100), default="cinematic")
    audio_mode: Mapped[str] = mapped_column(String(32), default=AudioMode.VOICEOVER.value)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=4)

    # Script & continuity artifacts
    script_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    script_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    continuity_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_report: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    drive_folder_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    human_action_required: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    scenes: Mapped[List["Scene"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (
        UniqueConstraint("project_id", "scene_number", name="uq_project_scene_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    scene_description: Mapped[str] = mapped_column(Text, nullable=False)
    narration_text: Mapped[str] = mapped_column(Text, default="")
    visual_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    camera_movement: Mapped[str] = mapped_column(String(120), default="static")
    transition: Mapped[str] = mapped_column(String(50), default="cut")
    continuity_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_duration: Mapped[float] = mapped_column(Float, default=5.0)
    actual_duration: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=SceneStatus.PENDING.value, index=True)
    selected_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("providers.id"), nullable=True)
    generation_job_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_file_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    normalized_file_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    drive_file_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    audio_quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    visual_quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped["Project"] = relationship(back_populates="scenes")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_status_next_retry", "status", "next_retry_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    scene_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("scenes.id", ondelete="CASCADE"), nullable=True, index=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default=JobStatus.PENDING.value, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=4)
    worker_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("providers.id"), nullable=True)
    input_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    output_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)  # browser, official_api, mock, tts, text
    adapter_name: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    priority: Mapped[int] = mapped_column(Integer, default=10)
    health_status: Mapped[str] = mapped_column(String(32), default=ProviderHealth.DISABLED.value)
    circuit_state: Mapped[str] = mapped_column(String(16), default=CircuitState.CLOSED.value)
    supports_browser_automation: Mapped[bool] = mapped_column(Boolean, default=False)
    automation_permission_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_native_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    supported_resolutions: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["1080x1920"])
    supported_durations: Mapped[List[int]] = mapped_column(JSON, default=lambda: [5, 8])
    supported_aspect_ratios: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["9:16"])
    estimated_generation_time: Mapped[int] = mapped_column(Integer, default=60)
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    cooldown_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CreditRecord(Base):
    __tablename__ = "credits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("providers.id", ondelete="CASCADE"), nullable=False, index=True)
    observed_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    credit_unit: Mapped[str] = mapped_column(String(32), default="credits")
    credit_source: Mapped[str] = mapped_column(String(32), default="unknown")  # observed, estimated, manual, unknown
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reset_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # raw_clip, normalized_clip, narration, music, merged_video, final_video, thumbnail, captions
    local_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    drive_file_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    checksum_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    duration: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sample_rate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class PublishingRecord(Base):
    __tablename__ = "publishing"
    __table_args__ = (
        UniqueConstraint("project_id", "platform", name="uq_publishing_project_platform"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), default="youtube")
    publication_status: Mapped[str] = mapped_column(String(32), default=PublicationStatus.PENDING.value, index=True)
    visibility: Mapped[str] = mapped_column(String(24), default="PRIVATE")
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    title_candidates: Mapped[List[str]] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[List[str]] = mapped_column(JSON, default=list)
    keywords: Mapped[List[str]] = mapped_column(JSON, default=list)
    thumbnail_text: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    metadata_quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    upload_session_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    platform_video_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    platform_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    thumbnail_asset_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("assets.id", ondelete="SET NULL"), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Checkpoint(Base):
    __tablename__ = "checkpoints"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    checkpoint_name: Mapped[str] = mapped_column(String(120), nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    asset_manifest: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErrorRecord(Base):
    __tablename__ = "errors"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    worker_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    error_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    stack_trace_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recoverable: Mapped[bool] = mapped_column(Boolean, default=True)
    requires_human: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationRecord(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    recipient: Mapped[str] = mapped_column(String(128), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
