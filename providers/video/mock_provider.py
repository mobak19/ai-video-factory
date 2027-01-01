"""Mock video provider that generates real 1080x1920 H.264 MP4 clips via FFmpeg for zero-cost testing."""

from __future__ import annotations

import asyncio
import hashlib
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict

from providers.video.base import VideoProvider


class MockVideoProvider(VideoProvider):
    """Generates valid vertical MP4 test clips locally using FFmpeg."""

    provider_id = "mock_video"

    def __init__(self, work_dir: str = "./data/mock_clips") -> None:
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._jobs: Dict[str, Dict[str, Any]] = {}

    async def health_check(self) -> Dict[str, Any]:
        ffmpeg_ok = shutil.which("ffmpeg") is not None
        return {"healthy": ffmpeg_ok, "provider": self.provider_id, "ffmpeg": ffmpeg_ok}

    async def authenticate(self) -> Dict[str, Any]:
        return {"authenticated": True, "mode": "mock"}

    async def get_credit_status(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_id,
            "balance": None,
            "unit": "credits",
            "balance_type": "unknown",
            "confidence": 0.0,
        }

    async def submit_generation(self, request: Dict[str, Any]) -> Dict[str, Any]:
        job_id = f"mock-{uuid.uuid4().hex[:12]}"
        duration = int(request.get("duration_seconds", 5))
        scene_num = int(request.get("scene_number", 1))
        colors = ["0x0a192f", "0x112240", "0x1b263b", "0x0d1b2a", "0x162447", "0x1f4068"]
        color = colors[(scene_num - 1) % len(colors)]

        out_file = self.work_dir / f"{job_id}.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=1080x1920:r=30:d={duration}",
            "-vf",
            "drawbox=x=120:y=400:w=840:h=1120:color=cyan@0.25:t=4",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(out_file),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"MockVideoProvider FFmpeg failed: {stderr.decode('utf-8', errors='ignore')}")

        self._jobs[job_id] = {"status": "completed", "file": str(out_file)}
        return {"job_id": job_id, "status": "submitted", "provider": self.provider_id}

    async def get_generation_status(self, job_id: str) -> Dict[str, Any]:
        info = self._jobs.get(job_id)
        if not info:
            return {"job_id": job_id, "status": "failed", "error": "Unknown mock job"}
        return {"job_id": job_id, "status": info["status"]}

    async def download_result(self, job_id: str, destination: str) -> str:
        info = self._jobs.get(job_id)
        if not info or not Path(info["file"]).exists():
            raise FileNotFoundError(f"Mock clip not found for job {job_id}")
        dest_path = Path(destination)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(info["file"], dest_path)
        return str(dest_path)

    async def cancel_generation(self, job_id: str) -> bool:
        self._jobs.pop(job_id, None)
        return True
