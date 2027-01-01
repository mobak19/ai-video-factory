"""Video Idea management: normalization, duplicate detection, bulk import, and atomic reservation."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import IdeaStatus
from app.models.models import VideoIdea
from app.schemas.schemas import IdeaCreate


def normalize_topic(topic: str) -> str:
    """Normalize topic text for exact and fuzzy duplicate detection."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", topic.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_similarity(norm_a: str, norm_b: str) -> float:
    """Compute token/sequence similarity between two normalized topics."""
    if norm_a == norm_b:
        return 1.0
    return SequenceMatcher(None, norm_a, norm_b).ratio()


async def import_ideas(
    db: AsyncSession,
    ideas: List[IdeaCreate],
    similarity_threshold: float = 0.88,
) -> Dict[str, int]:
    """Import ideas in batch, skipping exact or near-duplicate topics."""
    existing_rows = (await db.execute(select(VideoIdea.normalized_topic))).scalars().all()
    existing_norms = list(existing_rows)
    existing_set = set(existing_norms)

    inserted = 0
    duplicates = 0

    for item in ideas:
        norm = normalize_topic(item.topic)
        if not norm:
            duplicates += 1
            continue

        max_sim = 0.0
        is_dup = norm in existing_set
        if not is_dup:
            norm_tokens = set(norm.split())
            for ex in existing_norms:
                if abs(len(norm) - len(ex)) > max(len(norm), len(ex)) * 0.2:
                    continue
                ex_tokens = set(ex.split())
                if len(norm_tokens & ex_tokens) < max(1, int(len(norm_tokens) * 0.6)):
                    continue
                sim = compute_similarity(norm, ex)
                if sim > max_sim:
                    max_sim = sim
                if sim >= similarity_threshold:
                    is_dup = True
                    break

        if is_dup:
            duplicates += 1
            continue

        idea = VideoIdea(
            topic=item.topic.strip(),
            normalized_topic=norm,
            category=item.category.strip(),
            subcategory=item.subcategory,
            description=item.description,
            suggested_hook=item.suggested_hook,
            suggested_visual_style=item.suggested_visual_style,
            target_audience=item.target_audience,
            priority=item.priority,
            status=IdeaStatus.AVAILABLE.value,
            estimated_difficulty=item.estimated_difficulty,
            estimated_duration=item.estimated_duration,
            research_required=item.research_required,
            originality_notes=item.originality_notes,
            duplicate_risk_score=round(max_sim, 3),
            source=item.source,
            tags=item.tags,
        )
        db.add(idea)
        existing_norms.append(norm)
        existing_set.add(norm)
        inserted += 1

    await db.flush()
    return {"inserted": inserted, "duplicates_skipped": duplicates}


def parse_ideas_csv(csv_content: str) -> List[IdeaCreate]:
    """Parse CSV text into IdeaCreate objects."""
    reader = csv.DictReader(io.StringIO(csv_content))
    results: List[IdeaCreate] = []
    for row in reader:
        topic = (row.get("topic") or "").strip()
        if not topic:
            continue
        results.append(
            IdeaCreate(
                topic=topic,
                category=(row.get("category") or "General").strip(),
                subcategory=row.get("subcategory") or None,
                description=row.get("description") or None,
                suggested_hook=row.get("suggested_hook") or None,
                priority=int(row.get("priority") or 5),
                estimated_duration=int(row.get("estimated_duration") or 60),
                source=row.get("source") or "csv_import",
                tags=[t.strip() for t in (row.get("tags") or "").split(",") if t.strip()],
            )
        )
    return results


async def reserve_next_idea(
    db: AsyncSession,
    preferred_category: Optional[str] = None,
) -> Optional[VideoIdea]:
    """Atomically select and reserve the highest-priority available idea."""
    stmt = (
        select(VideoIdea)
        .where(VideoIdea.status == IdeaStatus.AVAILABLE.value)
        .order_by(VideoIdea.priority.desc(), VideoIdea.created_at.asc())
        .limit(1)
    )
    if preferred_category:
        stmt = stmt.where(VideoIdea.category == preferred_category)

    # Use FOR UPDATE on PostgreSQL; SQLite serializes writes at transaction level
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    idea = (await db.execute(stmt)).scalar_one_or_none()
    if idea is None and preferred_category:
        # Fallback to any category
        return await reserve_next_idea(db, preferred_category=None)

    if idea is None:
        return None

    now = datetime.now(timezone.utc)
    idea.status = IdeaStatus.RESERVED.value
    idea.selected_at = now
    idea.updated_at = now
    await db.flush()
    return idea
