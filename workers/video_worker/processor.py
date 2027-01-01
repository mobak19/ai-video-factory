"""FFmpeg video processing pipeline: normalization, concatenation, captions, audio sync, export manifest."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from workers.video_worker.inspector import probe_media


async def _run_ffmpeg(cmd: List[str]) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    err = stderr.decode("utf-8", errors="ignore")
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg command failed ({proc.returncode}): {' '.join(cmd)}\n{err[-1500:]}")
    return err


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


async def normalize_clip(
    input_path: str,
    output_path: str,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    crf: int = 20,
    preset: str = "medium",
) -> str:
    """Normalize a clip to 1080x1920, 30 FPS, H.264 yuv420p, AAC 48kHz stereo."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    info = await probe_media(input_path)
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    duration = float(info.get("format", {}).get("duration") or 5.0)

    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1,fps={fps}"
    if has_audio:
        cmd = [
            "ffmpeg", "-y", "-i", input_path,
            "-vf", vf,
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(out),
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", input_path,
            "-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf", vf,
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            str(out),
        ]
    await _run_ffmpeg(cmd)
    return str(out)


async def concatenate_clips(clip_paths: List[str], output_path: str) -> str:
    """Concatenate normalized clips using FFmpeg concat demuxer."""
    if not clip_paths:
        raise ValueError("No clip_paths provided for concatenation")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    concat_file = out.parent / f"{out.stem}_concat.txt"
    lines = [f"file '{Path(p).resolve()}'" for p in clip_paths]
    concat_file.write_text("\n".join(lines), encoding="utf-8")

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", "-movflags", "+faststart", str(out),
    ]
    await _run_ffmpeg(cmd)
    return str(out)


def generate_srt(scenes: List[Dict[str, Any]], srt_path: str) -> str:
    """Generate mobile-friendly SRT captions from scene narration and durations."""
    def _fmt(sec: float) -> str:
        ms = int((sec - int(sec)) * 1000)
        s = int(sec) % 60
        m = (int(sec) // 60) % 60
        h = int(sec) // 3600
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    t = 0.0
    blocks: List[str] = []
    for idx, sc in enumerate(scenes, start=1):
        dur = float(sc.get("duration_seconds") or sc.get("target_duration") or 5.0)
        text = (sc.get("narration") or sc.get("narration_text") or "").strip()
        if text:
            blocks.append(f"{idx}\n{_fmt(t)} --> {_fmt(t + dur)}\n{text}\n")
        t += dur

    out = Path(srt_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(blocks), encoding="utf-8")
    return str(out)


async def mux_audio_and_captions(
    video_path: str,
    output_path: str,
    *,
    narration_audio_path: Optional[str] = None,
    srt_path: Optional[str] = None,
    burn_captions: bool = True,
    preset: str = "medium",
    crf: int = 20,
) -> Dict[str, Any]:
    """Mix narration audio (with loudness normalization) and optionally burn SRT captions."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = ["ffmpeg", "-y", "-i", video_path]
    if narration_audio_path:
        cmd.extend(["-i", narration_audio_path])

    vf_parts = []
    if srt_path and burn_captions:
        escaped_srt = str(Path(srt_path).resolve()).replace(":", "\\:").replace("'", "\\'")
        vf_parts.append(
            f"subtitles='{escaped_srt}':force_style='Fontsize=14,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=80,Alignment=2'"
        )

    if vf_parts:
        cmd.extend(["-vf", ",".join(vf_parts), "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"])
    else:
        cmd.extend(["-c:v", "copy"])

    if narration_audio_path:
        cmd.extend([
            "-map", "0:v:0", "-map", "1:a:0",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest",
        ])
    else:
        cmd.extend(["-c:a", "copy"])

    cmd.extend(["-movflags", "+faststart", str(out)])
    await _run_ffmpeg(cmd)

    info = await probe_media(str(out))
    return {
        "output_path": str(out),
        "checksum_sha256": sha256_file(str(out)),
        "file_size": out.stat().st_size,
        "duration": float(info.get("format", {}).get("duration") or 0.0),
        "command": " ".join(cmd),
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
