"""FFprobe media inspection, audio analysis, and 0-100 Quality Assurance scoring."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


async def probe_media(file_path: str) -> Dict[str, Any]:
    """Run ffprobe and return parsed streams and format metadata."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        file_path,
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {file_path}: {stderr.decode('utf-8', errors='ignore')}")
    return json.loads(stdout.decode("utf-8"))


async def inspect_audio(file_path: str) -> Dict[str, Any]:
    """Inspect whether a clip has a usable audio stream."""
    info = await probe_media(file_path)
    audio_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    if not audio_streams:
        return {"has_audio": False, "usable": False, "reason": "No audio stream"}

    a = audio_streams[0]
    duration = float(a.get("duration") or info.get("format", {}).get("duration") or 0.0)

    # Check mean volume via volumedetect
    cmd = ["ffmpeg", "-i", file_path, "-af", "volumedetect", "-vn", "-sn", "-dn", "-f", "null", "-"]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    err_text = stderr.decode("utf-8", errors="ignore")

    mean_vol = -91.0
    max_vol = -91.0
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", err_text)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", err_text)
    if m_mean:
        mean_vol = float(m_mean.group(1))
    if m_max:
        max_vol = float(m_max.group(1))

    is_silent = mean_vol <= -60.0
    is_clipping = max_vol >= -0.1
    return {
        "has_audio": True,
        "usable": not is_silent and duration > 0.5,
        "duration": duration,
        "sample_rate": int(a.get("sample_rate") or 0),
        "mean_volume_db": mean_vol,
        "max_volume_db": max_vol,
        "is_silent": is_silent,
        "is_clipping": is_clipping,
    }


async def score_final_video(
    file_path: str,
    *,
    expected_min_duration: float = 25.0,
    expected_max_duration: float = 65.0,
    require_audio: bool = True,
    metadata_present: bool = True,
) -> Dict[str, Any]:
    """Run technical, visual, audio, and content QA checks and return a 0-100 score."""
    path = Path(file_path)
    if not path.exists() or path.stat().st_size < 1024:
        return {"score": 0.0, "passed": False, "issues": ["File missing or too small"]}

    info = await probe_media(file_path)
    streams = info.get("streams", [])
    fmt = info.get("format", {})
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    score = 100.0
    issues: List[str] = []

    if not video_streams:
        return {"score": 0.0, "passed": False, "issues": ["No video stream"]}

    v = video_streams[0]
    width = int(v.get("width") or 0)
    height = int(v.get("height") or 0)
    codec = v.get("codec_name")
    duration = float(fmt.get("duration") or v.get("duration") or 0.0)

    if (width, height) != (1080, 1920):
        score -= 20.0
        issues.append(f"Unexpected resolution {width}x{height} (expected 1080x1920)")
    if codec != "h264":
        score -= 10.0
        issues.append(f"Unexpected video codec {codec} (expected h264)")
    if duration < expected_min_duration or duration > expected_max_duration:
        score -= 15.0
        issues.append(f"Duration {duration:.1f}s outside [{expected_min_duration}, {expected_max_duration}]")

    if require_audio:
        if not audio_streams:
            score -= 25.0
            issues.append("Missing required audio stream")
        else:
            aud = await inspect_audio(file_path)
            if aud.get("is_silent"):
                score -= 15.0
                issues.append("Audio stream is silent")
            if aud.get("is_clipping"):
                score -= 5.0
                issues.append("Audio clipping detected")

    if not metadata_present:
        score -= 10.0
        issues.append("Missing metadata")

    final_score = max(0.0, round(score, 2))
    return {
        "score": final_score,
        "passed": final_score >= 65.0,
        "width": width,
        "height": height,
        "codec": codec,
        "duration": round(duration, 2),
        "file_size": path.stat().st_size,
        "issues": issues,
    }
