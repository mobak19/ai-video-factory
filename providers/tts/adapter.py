"""Provider-independent Text-to-Speech (TTS) adapters: EdgeTTS + MockSilentTTS."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from app.core.config import get_settings


class TTSProvider(ABC):
    @abstractmethod
    async def synthesize(
        self,
        text: str,
        output_path: str,
        *,
        voice: str = "default",
        language: str = "en",
        rate: float = 1.0,
    ) -> str:
        """Synthesize narration audio to output_path."""


class EdgeTTSProvider(TTSProvider):
    """Free neural TTS using Microsoft Edge's online speech service via edge-tts."""

    def __init__(self, default_voice: Optional[str] = None) -> None:
        self.default_voice = default_voice or get_settings().TTS_VOICE

    async def synthesize(
        self,
        text: str,
        output_path: str,
        *,
        voice: str = "default",
        language: str = "en",
        rate: float = 1.0,
    ) -> str:
        import edge_tts

        chosen_voice = self.default_voice if voice in {"default", ""} else voice
        pct = int(round((rate - 1.0) * 100))
        rate_str = f"{pct:+d}%"

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        mp3_tmp = out.with_suffix(".mp3")

        import logging
        _log = logging.getLogger(__name__)

        last_exc = None
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(text=text, voice=chosen_voice, rate=rate_str)
                await communicate.save(str(mp3_tmp))
                last_exc = None
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                _log.warning("EdgeTTS attempt %d failed: %s", attempt + 1, exc)
                try:
                    mp3_tmp.unlink(missing_ok=True)
                except OSError:
                    pass
                await asyncio.sleep(2 ** attempt)
        if last_exc is not None:
            _log.warning("EdgeTTS unavailable; falling back to silent TTS track.")
            return await MockSilentTTSProvider().synthesize(
                text, output_path, voice=voice, language=language, rate=rate
            )

        if out.suffix.lower() != ".mp3":
            cmd = [
                "ffmpeg", "-y", "-i", str(mp3_tmp),
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out),
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            _, stderr = await proc.communicate()
            mp3_tmp.unlink(missing_ok=True)
            if proc.returncode != 0:
                raise RuntimeError(f"EdgeTTS FFmpeg conversion failed: {stderr.decode('utf-8', errors='ignore')}")
            return str(out)

        mp3_tmp.replace(out)
        return str(out)


class MockSilentTTSProvider(TTSProvider):
    """Generates a clean soft-tone WAV track matching estimated speech duration via FFmpeg."""

    async def synthesize(
        self,
        text: str,
        output_path: str,
        *,
        voice: str = "default",
        language: str = "en",
        rate: float = 1.0,
    ) -> str:
        words = max(1, len(text.split()))
        duration = max(2.0, min(60.0, (words / 2.5) / max(rate, 0.5)))
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=220:sample_rate=48000:duration={duration:.2f}",
            "-af",
            "volume=0.05",
            "-c:a",
            "pcm_s16le",
            str(out),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"MockTTS FFmpeg failed: {stderr.decode('utf-8', errors='ignore')}")
        return str(out)


def get_tts_provider() -> TTSProvider:
    cfg = get_settings()
    if cfg.TTS_PROVIDER.lower() == "edge":
        return EdgeTTSProvider()
    return MockSilentTTSProvider()
