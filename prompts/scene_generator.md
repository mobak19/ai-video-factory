---
id: scene_generator
version: "1.0.0"
---
# Scene Planning Prompt

Break the following script into visual scenes for a {target_duration}-second vertical (9:16) YouTube Short.

Script:
{script}

Provider Capabilities:
{provider_capabilities}

Visual Style: {visual_style}
Continuity Requirements: {continuity_requirements}

Return strict JSON:
{{
  "project_title": "...",
  "target_duration_seconds": {target_duration},
  "continuity": {{
    "character_appearance": "...",
    "clothing": "...",
    "lighting": "...",
    "environment": "...",
    "camera_style": "...",
    "color_palette": "...",
    "visual_mood": "...",
    "aspect_ratio": "9:16"
  }},
  "scenes": [
    {{
      "scene_number": 1,
      "duration_seconds": 5,
      "narration": "...",
      "visual_description": "...",
      "camera_movement": "...",
      "transition": "cut",
      "visual_prompt": "...",
      "negative_prompt": "blurry, watermark, text overlay, distorted faces, low quality",
      "continuity_notes": "..."
    }}
  ]
}}
