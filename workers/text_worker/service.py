"""Text generation service: script generation, validation, scene planning, and metadata."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from providers.text.adapter import TextProvider, get_text_provider

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


def load_prompt_template(name: str) -> Tuple[str, str]:
    """Load a versioned prompt template and return (version, body)."""
    path = PROMPTS_DIR / f"{name}.md"
    raw = path.read_text(encoding="utf-8")
    version = "1.0.0"
    m = re.search(r'version:\s*["\']?([^"\'\n]+)', raw)
    if m:
        version = m.group(1).strip()
    # Strip YAML frontmatter
    parts = raw.split("---", 2)
    body = parts[2].strip() if len(parts) == 3 else raw
    return version, body


def validate_script(script_data: Dict[str, Any], target_duration: int = 60) -> Tuple[bool, List[str]]:
    """Validate generated script JSON for completeness, length, and repetition."""
    errors: List[str] = []
    if not isinstance(script_data, dict):
        return False, ["Output is not a JSON object"]

    full_script = (script_data.get("full_script") or "").strip()
    hook = (script_data.get("hook") or "").strip()
    ending = (script_data.get("ending_cta") or "").strip()
    segments = script_data.get("narration_segments") or []

    if not full_script:
        errors.append("Empty full_script")
    if not hook:
        errors.append("Missing hook")
    if not ending:
        errors.append("Missing ending_cta")
    if not segments:
        errors.append("Missing narration_segments")

    words = full_script.split()
    min_words = max(25, int(target_duration * 1.0))
    max_words = max(180, int(target_duration * 3.5))
    if len(words) < min_words:
        errors.append(f"Script too short ({len(words)} words < {min_words})")
    if len(words) > max_words:
        errors.append(f"Script too long ({len(words)} words > {max_words})")

    # Check repeated sentences
    sentences = [s.strip().lower() for s in re.split(r"[.!?]+", full_script) if s.strip()]
    if len(sentences) != len(set(sentences)):
        errors.append("Repeated sentences detected")

    return len(errors) == 0, errors


async def generate_and_validate_script(
    topic: str,
    category: str,
    *,
    target_duration: int = 60,
    language: str = "en",
    target_audience: str = "General audience",
    tone: str = "Engaging, concise, educational",
    provider: TextProvider | None = None,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """Generate a script and validate it with corrective feedback retries."""
    provider = provider or get_text_provider()
    version, template = load_prompt_template("script_generator")
    prompt = template.format(
        topic=topic,
        category=category,
        target_duration=target_duration,
        language=language,
        target_audience=target_audience,
        tone=tone,
        factual_requirements="Flag any unverified claims in verification_flags.",
        content_constraints="Original wording only. No copyright-sensitive text.",
    )

    last_errors: List[str] = []
    for attempt in range(max_retries + 1):
        effective_prompt = prompt
        if last_errors:
            effective_prompt += f"\n\nFix these validation errors from your previous attempt: {last_errors}"
        res = await provider.generate_json(effective_prompt)
        parsed = res.get("parsed", {})
        ok, errs = validate_script(parsed, target_duration=target_duration)
        if ok:
            return {
                "valid": True,
                "prompt_version": version,
                "model_id": res.get("model_id"),
                "raw": res.get("raw"),
                "parsed": parsed,
                "token_usage": res.get("token_usage"),
            }
        last_errors = errs

    return {"valid": False, "errors": last_errors, "prompt_version": version}


async def plan_scenes(
    script_text: str,
    *,
    target_duration: int = 60,
    provider_durations: List[int] | None = None,
    visual_style: str = "Cinematic vertical documentary",
    provider: TextProvider | None = None,
) -> Dict[str, Any]:
    """Break a validated script into scenes tailored to provider clip durations."""
    provider = provider or get_text_provider()
    durations = provider_durations or [5]
    version, template = load_prompt_template("scene_generator")
    prompt = template.format(
        script=script_text,
        target_duration=target_duration,
        provider_capabilities=f"Supported clip durations: {durations} seconds, aspect ratio 9:16",
        visual_style=visual_style,
        continuity_requirements="Maintain consistent lighting, color palette, and subject appearance across all scenes.",
    )
    res = await provider.generate_json(prompt)
    return {
        "prompt_version": version,
        "model_id": res.get("model_id"),
        "parsed": res.get("parsed", {}),
    }


async def generate_metadata(
    script_text: str,
    project_title: str,
    *,
    language: str = "en",
    provider: TextProvider | None = None,
) -> Dict[str, Any]:
    """Generate YouTube Shorts title candidates, description, hashtags, and thumbnail text."""
    provider = provider or get_text_provider()
    version, template = load_prompt_template("metadata_generator")
    prompt = template.format(
        script=script_text,
        project_title=project_title,
        language=language,
        target_platform="YouTube Shorts",
    )
    res = await provider.generate_json(prompt)
    return {
        "prompt_version": version,
        "model_id": res.get("model_id"),
        "parsed": res.get("parsed", {}),
    }
