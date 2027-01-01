"""Explicit 23-state Project State Machine with idempotency, checkpoints, and audit logging."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ProjectState
from app.models.models import AuditLog, Checkpoint, Project

ALLOWED_TRANSITIONS: Dict[ProjectState, Set[ProjectState]] = {
    ProjectState.CREATED: {
        ProjectState.TOPIC_RESERVED,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
        ProjectState.FAILED,
    },
    ProjectState.TOPIC_RESERVED: {
        ProjectState.SCRIPT_GENERATING,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
        ProjectState.FAILED,
    },
    ProjectState.SCRIPT_GENERATING: {
        ProjectState.SCRIPT_READY,
        ProjectState.RETRYING,
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.SCRIPT_READY: {
        ProjectState.SCENES_PLANNED,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
        ProjectState.FAILED,
    },
    ProjectState.SCENES_PLANNED: {
        ProjectState.PROMPTS_READY,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.PROMPTS_READY: {
        ProjectState.GENERATION_QUEUED,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.GENERATION_QUEUED: {
        ProjectState.GENERATING_SCENES,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
        ProjectState.FAILED,
    },
    ProjectState.GENERATING_SCENES: {
        ProjectState.SCENES_READY,
        ProjectState.RETRYING,
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.SCENES_READY: {
        ProjectState.AUDIO_PROCESSING,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.AUDIO_PROCESSING: {
        ProjectState.VIDEO_PROCESSING,
        ProjectState.RETRYING,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.VIDEO_PROCESSING: {
        ProjectState.QUALITY_CHECK,
        ProjectState.RETRYING,
        ProjectState.PAUSED,
        ProjectState.FAILED,
    },
    ProjectState.QUALITY_CHECK: {
        ProjectState.READY_FOR_REVIEW,
        ProjectState.READY_TO_PUBLISH,
        ProjectState.GENERATING_SCENES,  # targeted scene regeneration
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.FAILED,
    },
    ProjectState.READY_FOR_REVIEW: {
        ProjectState.READY_TO_PUBLISH,
        ProjectState.GENERATING_SCENES,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
    },
    ProjectState.READY_TO_PUBLISH: {
        ProjectState.PUBLISHING,
        ProjectState.PAUSED,
        ProjectState.CANCELLED,
    },
    ProjectState.PUBLISHING: {
        ProjectState.PUBLISHED,
        ProjectState.RETRYING,
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.FAILED,
    },
    ProjectState.PUBLISHED: {
        ProjectState.COMPLETED,
    },
    ProjectState.COMPLETED: set(),
    ProjectState.PAUSED: set(ProjectState),  # can resume to previous stage or cancel
    ProjectState.RETRYING: {
        ProjectState.SCRIPT_GENERATING,
        ProjectState.GENERATING_SCENES,
        ProjectState.AUDIO_PROCESSING,
        ProjectState.VIDEO_PROCESSING,
        ProjectState.PUBLISHING,
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.FAILED,
    },
    ProjectState.FAILED: {
        ProjectState.RETRYING,
        ProjectState.WAITING_FOR_HUMAN,
        ProjectState.CANCELLED,
    },
    ProjectState.WAITING_FOR_HUMAN: {
        ProjectState.RETRYING,
        ProjectState.SCRIPT_GENERATING,
        ProjectState.GENERATING_SCENES,
        ProjectState.READY_TO_PUBLISH,
        ProjectState.CANCELLED,
        ProjectState.FAILED,
    },
    ProjectState.CANCELLED: set(),
}


class InvalidStateTransitionError(ValueError):
    """Raised when a project attempts an invalid state transition."""


async def transition_project_state(
    db: AsyncSession,
    project: Project,
    target_state: ProjectState,
    *,
    actor: str = "system",
    checkpoint_name: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
    asset_manifest: Optional[Dict[str, Any]] = None,
) -> bool:
    """Transition a project safely, recording a checkpoint and audit log.

    Returns True if a transition occurred, False if already in target_state (idempotent).
    """
    current = ProjectState(project.status)
    if current == target_state:
        return False

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target_state not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition project {project.id} from {current.value} to {target_state.value}"
        )

    now = datetime.now(timezone.utc)
    if target_state == ProjectState.PAUSED:
        project.previous_stage = current.value

    project.status = target_state.value
    project.current_stage = target_state.value
    project.updated_at = now
    if target_state == ProjectState.TOPIC_RESERVED and project.started_at is None:
        project.started_at = now
    if target_state == ProjectState.COMPLETED:
        project.completed_at = now

    checkpoint = Checkpoint(
        project_id=project.id,
        stage=target_state.value,
        checkpoint_name=checkpoint_name or f"transition:{current.value}->{target_state.value}",
        payload=payload or {},
        asset_manifest=asset_manifest or {},
        completed_at=now,
    )
    db.add(checkpoint)

    audit = AuditLog(
        actor=actor,
        action="project.state_transition",
        entity_type="project",
        entity_id=str(project.id),
        details={"from": current.value, "to": target_state.value, "checkpoint": checkpoint.checkpoint_name},
        created_at=now,
    )
    db.add(audit)
    await db.flush()
    return True
