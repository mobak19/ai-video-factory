---
id: metadata_generator
version: "1.0.0"
---
# Metadata Generator Prompt

Generate YouTube Shorts metadata for:
- Project Title: {project_title}
- Language: {language}
- Target Platform: {target_platform}

Script:
{script}

Return strict JSON:
{{
  "title_candidates": ["...", "...", "..."],
  "recommended_title": "...",
  "description": "...",
  "hashtags": ["#Shorts", "..."],
  "keywords": ["..."],
  "thumbnail_text": "MAX 5 WORDS"
}}
