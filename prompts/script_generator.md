---
id: script_generator
version: "1.0.0"
---
# Script Generator Prompt

Generate an original YouTube Shorts script for:
- Topic: {topic}
- Category: {category}
- Target Duration: {target_duration} seconds
- Language: {language}
- Target Audience: {target_audience}
- Tone: {tone}
- Factual Requirements: {factual_requirements}
- Content Constraints: {content_constraints}

Requirements:
1. Start with a strong 2-second hook.
2. Use short, punchy sentences suitable for voiceover.
3. Maintain a clear, logical narrative sequence with an engaging ending.
4. No fabricated factual claims, unsupported statistics, or filler.
5. Flag any factual claims that require verification in `verification_flags`.

Return strict JSON:
{{
  "title": "...",
  "hook": "...",
  "narration_segments": ["..."],
  "ending_cta": "...",
  "full_script": "...",
  "estimated_duration_seconds": {target_duration},
  "verification_flags": []
}}
