"""Configurable text generation adapters (Gemini + Mock)."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from app.core.config import get_settings


class TextProvider(ABC):
    """Abstract interface for text/script/scene/metadata generation."""

    model_id: str = "unknown"

    @abstractmethod
    async def generate_json(self, prompt: str, *, temperature: float = 0.7) -> Dict[str, Any]:
        """Generate structured JSON from a prompt."""


class GeminiTextAdapter(TextProvider):
    """Official Google Gemini API adapter via google-genai."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        cfg = get_settings()
        self.api_key = api_key or cfg.GEMINI_API_KEY
        self.model_id = model or cfg.GEMINI_MODEL
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured")

    async def generate_json(self, prompt: str, *, temperature: float = 0.7) -> Dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json",
            ),
        )
        raw_text = response.text or "{}"
        parsed = json.loads(raw_text)
        usage = getattr(response, "usage_metadata", None)
        return {
            "raw": raw_text,
            "parsed": parsed,
            "model_id": self.model_id,
            "token_usage": {
                "prompt_tokens": getattr(usage, "prompt_token_count", None),
                "candidates_tokens": getattr(usage, "candidates_token_count", None),
            }
            if usage
            else None,
        }


class MockTextAdapter(TextProvider):
    """Deterministic mock text provider for zero-cost testing without API keys."""

    def __init__(self) -> None:
        self.model_id = "mock-text-v1"

    async def generate_json(self, prompt: str, *, temperature: float = 0.7) -> Dict[str, Any]:
        low = prompt.lower()
        if "narration_segments" in low or "script generator" in low:
            parsed = {
                "title": "Why Deep Ocean Trenches Glow",
                "hook": "At 4,000 meters below the ocean, sunlight vanishes—yet the water is alive with light.",
                "narration_segments": [
                    "At 4,000 meters below the ocean, sunlight vanishes completely.",
                    "Yet over seventy percent of deep-sea creatures produce their own light.",
                    "This chemical reaction, called bioluminescence, uses luciferin and oxygen.",
                    "Predators use it as a lure, while prey use it to vanish against faint overhead glow.",
                    "Even in total darkness, nature engineers its own neon ecosystem.",
                ],
                "ending_cta": "Follow for more hidden science in 60 seconds.",
                "full_script": (
                    "At 4,000 meters below the ocean, sunlight vanishes completely. "
                    "Yet over seventy percent of deep-sea creatures produce their own light. "
                    "This chemical reaction, called bioluminescence, uses luciferin and oxygen. "
                    "Predators use it as a lure, while prey use it to vanish against faint overhead glow. "
                    "Even in total darkness, nature engineers its own neon ecosystem. "
                    "Follow for more hidden science in 60 seconds."
                ),
                "estimated_duration_seconds": 30,
                "verification_flags": [],
            }
        elif "scenes" in low and "continuity" in low:
            parsed = {
                "project_title": "Why Deep Ocean Trenches Glow",
                "target_duration_seconds": 30,
                "continuity": {
                    "character_appearance": "Deep-sea bioluminescent jellyfish",
                    "clothing": "N/A",
                    "lighting": "Dark abyssal blue with cyan bioluminescent glow",
                    "environment": "Deep ocean trench",
                    "camera_style": "Macro underwater documentary 9:16",
                    "color_palette": "Deep navy, electric cyan, violet",
                    "visual_mood": "Mysterious and awe-inspiring",
                    "aspect_ratio": "9:16",
                },
                "scenes": [
                    {
                        "scene_number": 1,
                        "duration_seconds": 5,
                        "narration": "At 4,000 meters below the ocean, sunlight vanishes completely.",
                        "visual_description": "Descending into pitch-black abyssal ocean water with faint particles.",
                        "camera_movement": "Slow downward tilt",
                        "transition": "cut",
                        "visual_prompt": "Vertical 9:16 cinematic underwater shot descending into dark abyssal ocean, suspended marine snow, moody deep blue lighting",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Maintain dark abyssal blue palette",
                    },
                    {
                        "scene_number": 2,
                        "duration_seconds": 5,
                        "narration": "Yet over seventy percent of deep-sea creatures produce their own light.",
                        "visual_description": "Glowing cyan jellyfish pulsing gently in dark water.",
                        "camera_movement": "Slow push in",
                        "transition": "cut",
                        "visual_prompt": "Vertical 9:16 glowing bioluminescent cyan jellyfish pulsing in dark deep sea, crisp macro detail",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Same abyssal blue water and cyan glow",
                    },
                    {
                        "scene_number": 3,
                        "duration_seconds": 5,
                        "narration": "This chemical reaction, called bioluminescence, uses luciferin and oxygen.",
                        "visual_description": "Close-up of glowing blue-violet comb jelly cilia.",
                        "camera_movement": "Macro pan right",
                        "transition": "cut",
                        "visual_prompt": "Vertical 9:16 macro shot of translucent comb jelly with iridescent cyan and violet light waves",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Consistent cyan-violet bioluminescence",
                    },
                    {
                        "scene_number": 4,
                        "duration_seconds": 5,
                        "narration": "Predators use it as a lure, while prey use it to vanish.",
                        "visual_description": "Deep sea anglerfish lure glowing softly in darkness.",
                        "camera_movement": "Static dramatic frame",
                        "transition": "cut",
                        "visual_prompt": "Vertical 9:16 cinematic shot of glowing bioluminescent lure floating in dark ocean abyss",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Dark background, cyan lure",
                    },
                    {
                        "scene_number": 5,
                        "duration_seconds": 5,
                        "narration": "Even in total darkness, nature engineers its own neon ecosystem.",
                        "visual_description": "Wide shot of multiple glowing deep-sea organisms drifting.",
                        "camera_movement": "Slow pull back",
                        "transition": "cut",
                        "visual_prompt": "Vertical 9:16 wide underwater shot of glowing bioluminescent plankton and jellyfish in dark ocean",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Consistent color palette",
                    },
                    {
                        "scene_number": 6,
                        "duration_seconds": 5,
                        "narration": "Follow for more hidden science in 60 seconds.",
                        "visual_description": "Glowing particles swirling upward into darkness.",
                        "camera_movement": "Upward drift",
                        "transition": "fade",
                        "visual_prompt": "Vertical 9:16 bioluminescent blue particles swirling upward in dark ocean water, clean frame",
                        "negative_prompt": "blurry, watermark, text, distorted",
                        "continuity_notes": "Clean ending frame",
                    },
                ],
            }
        elif "title_candidates" in low or "metadata" in low:
            parsed = {
                "title_candidates": [
                    "Why Deep Ocean Creatures Glow in the Dark",
                    "The Neon Science of the Deep Ocean",
                    "How Bioluminescence Works 4,000 Meters Down",
                ],
                "recommended_title": "The Neon Science of the Deep Ocean",
                "description": "Over 70% of deep-sea creatures create their own light through bioluminescence. Here is how it works.",
                "hashtags": ["#Shorts", "#Science", "#Ocean", "#Bioluminescence"],
                "keywords": ["bioluminescence", "deep sea", "ocean science", "shorts"],
                "thumbnail_text": "OCEAN NEON LIGHT",
            }
        else:
            parsed = {"status": "ok"}

        return {
            "raw": json.dumps(parsed),
            "parsed": parsed,
            "model_id": self.model_id,
            "token_usage": {"prompt_tokens": 100, "candidates_tokens": 150},
        }


def get_text_provider() -> TextProvider:
    cfg = get_settings()
    if cfg.TEXT_PROVIDER_MODE.lower() == "gemini" and cfg.GEMINI_API_KEY:
        return GeminiTextAdapter()
    return MockTextAdapter()
