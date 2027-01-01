"""Pydantic schemas for API requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class IdeaCreate(BaseModel):
    topic: str = Field(..., min_length=3, max_length=500)
    category: str = Field(..., min_length=2, max_length=100)
    subcategory: Optional[str] = None
    description: Optional[str] = None
    suggested_hook: Optional[str] = None
    suggested_visual_style: Optional[str] = None
    target_audience: str = "General audience"
    priority: int = Field(default=5, ge=1, le=10)
    estimated_difficulty: str = "medium"
    estimated_duration: int = Field(default=60, ge=15, le=180)
    research_required: bool = False
    originality_notes: Optional[str] = None
    source: str = "manual"
    tags: List[str] = Field(default_factory=list)


class IdeaUpdate(BaseModel):
    topic: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[int] = Field(default=None, ge=1, le=10)
    status: Optional[str] = None
    tags: Optional[List[str]] = None


class IdeaOut(BaseModel):
    id: UUID
    topic: str
    category: str
    subcategory: Optional[str]
    description: Optional[str]
    priority: int
    status: str
    estimated_duration: int
    duplicate_risk_score: float
    source: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IdeaImportRequest(BaseModel):
    ideas: List[IdeaCreate]


class IdeaGenerateRequest(BaseModel):
    categories: List[str] = Field(default_factory=lambda: ["Science", "Technology", "Space", "Nature", "History"])
    count_per_category: int = Field(default=10, ge=1, le=100)


class ProjectCreate(BaseModel):
    idea_id: Optional[UUID] = None
    project_name: Optional[str] = None
    target_duration: int = Field(default=60, ge=30, le=60)
    aspect_ratio: str = "9:16"
    language: str = "en"
    voice_profile: str = "default"
    style_profile: str = "cinematic"
    audio_mode: str = "VOICEOVER"
    priority: int = Field(default=5, ge=1, le=10)


class ProjectUpdate(BaseModel):
    project_name: Optional[str] = None
    script_text: Optional[str] = None
    priority: Optional[int] = Field(default=None, ge=1, le=10)
    audio_mode: Optional[str] = None


class SceneUpdate(BaseModel):
    scene_description: Optional[str] = None
    narration_text: Optional[str] = None
    visual_prompt: Optional[str] = None
    negative_prompt: Optional[str] = None
    target_duration: Optional[float] = None


class SceneOut(BaseModel):
    id: UUID
    project_id: UUID
    scene_number: int
    scene_description: str
    narration_text: str
    visual_prompt: str
    negative_prompt: str
    target_duration: float
    actual_duration: Optional[float]
    status: str
    has_audio: bool
    retry_count: int

    model_config = {"from_attributes": True}


class ProjectOut(BaseModel):
    id: UUID
    idea_id: Optional[UUID]
    project_name: str
    status: str
    current_stage: str
    target_duration: int
    actual_duration: Optional[float]
    aspect_ratio: str
    language: str
    audio_mode: str
    quality_score: Optional[float]
    human_action_required: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProviderUpdate(BaseModel):
    enabled: Optional[bool] = None
    priority: Optional[int] = None
    config: Optional[Dict[str, Any]] = None


class SystemSettingsPatch(BaseModel):
    settings: Dict[str, Any]
