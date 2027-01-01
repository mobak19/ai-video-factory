"""Thumbnail extraction and Pillow 1080x1920 template rendering."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont


async def extract_frame(video_path: str, output_image_path: str, timestamp_sec: float = 1.5) -> str:
    """Extract a sharp frame from the video using FFmpeg."""
    out = Path(output_image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-ss", f"{timestamp_sec:.2f}", "-i", video_path,
        "-frames:v", "1", "-q:v", "2", str(out),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"Frame extraction failed: {stderr.decode('utf-8', errors='ignore')}")
    return str(out)


async def generate_thumbnail(
    video_path: str,
    output_path: str,
    *,
    title_text: str = "",
    safe_margin: int = 100,
) -> str:
    """Generate a 1080x1920 PNG thumbnail with optional bold overlay text."""
    raw_frame = Path(output_path).with_suffix(".raw.png")
    await extract_frame(video_path, str(raw_frame), timestamp_sec=1.5)

    img = Image.open(raw_frame).convert("RGBA").resize((1080, 1920))
    if title_text.strip():
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        # Subtle dark banner in upper-middle safe area
        draw.rectangle([(safe_margin, 320), (1080 - safe_margin, 540)], fill=(10, 15, 30, 185))
        font = ImageFont.load_default()
        words = " ".join(title_text.strip().split()[:5]).upper()
        draw.text((1080 // 2, 430), words, fill=(255, 255, 255, 255), font=font, anchor="mm")
        img = Image.alpha_composite(img, overlay)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, format="PNG", optimize=True)
    raw_frame.unlink(missing_ok=True)
    return str(out)
