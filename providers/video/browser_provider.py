"""Compliant Playwright Browser Video Provider base class.

Strictly adheres to provider ToS:
- No CAPTCHA bypass, no anti-bot evasion, no fingerprint spoofing.
- Uses persistent authorized browser profiles and configurable YAML selectors.
- Marks AUTH_REQUIRED and pauses when session expires.
"""

from __future__ import annotations

import asyncio
import hashlib
import random
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from app.core.config import get_settings
from providers.video.base import VideoProvider


class BrowserAuthRequiredError(RuntimeError):
    """Raised when the persistent browser session is expired or unauthenticated."""


class BrowserSelectorError(RuntimeError):
    """Raised when a configured UI selector is missing (UI may have changed)."""


class BaseBrowserVideoProvider(VideoProvider):
    """Playwright-based browser automation provider driven by external selector YAML."""

    def __init__(self, provider_id: str, selector_config_path: str) -> None:
        self.provider_id = provider_id
        self.cfg = get_settings()
        self.selectors: Dict[str, Any] = yaml.safe_load(Path(selector_config_path).read_text(encoding="utf-8"))
        self.profile_dir = Path(self.cfg.BROWSER_PROFILES_DIR) / provider_id
        self.profile_dir.mkdir(parents=True, exist_ok=True)

    async def _launch_context(self, playwright: Any, headless: Optional[bool] = None):
        use_headless = self.cfg.BROWSER_HEADLESS if headless is None else headless
        return await playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.profile_dir),
            headless=use_headless,
            accept_downloads=True,
            viewport={"width": 1280, "height": 900},
        )

    async def health_check(self) -> Dict[str, Any]:
        if not self.selectors.get("automation_permission_verified", False):
            return {
                "healthy": False,
                "status": "DISABLED",
                "reason": "automation_permission_verified is false in selector config",
            }
        return {"healthy": True, "provider": self.provider_id, "url": self.selectors.get("base_url")}

    async def authenticate(self) -> Dict[str, Any]:
        """Verify existing persistent session; never bypasses login or CAPTCHAs."""
        from playwright.async_api import async_playwright

        base_url = self.selectors["base_url"]
        auth_marker = self.selectors["selectors"]["authenticated_marker"]
        async with async_playwright() as p:
            ctx = await self._launch_context(p, headless=True)
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            try:
                await page.goto(base_url, timeout=self.cfg.PLAYWRIGHT_TIMEOUT_MS)
                visible = await page.locator(auth_marker).first.is_visible(timeout=5000)
                if not visible:
                    raise BrowserAuthRequiredError(
                        f"Session not authenticated for {self.provider_id}. Run headed manual login."
                    )
                return {"authenticated": True, "provider": self.provider_id}
            finally:
                await ctx.close()

    async def get_credit_status(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_id,
            "balance": None,
            "unit": "credits",
            "balance_type": "unknown",
            "confidence": 0.0,
        }

    async def submit_generation(self, request: Dict[str, Any]) -> Dict[str, Any]:
        if not self.selectors.get("automation_permission_verified", False):
            raise PermissionError(f"Browser automation not permitted/verified for {self.provider_id}")

        from playwright.async_api import async_playwright

        sels = self.selectors["selectors"]
        async with async_playwright() as p:
            ctx = await self._launch_context(p)
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            try:
                await page.goto(self.selectors["base_url"], timeout=self.cfg.PLAYWRIGHT_TIMEOUT_MS)
                if not await page.locator(sels["authenticated_marker"]).first.is_visible(timeout=5000):
                    raise BrowserAuthRequiredError(f"Session expired for {self.provider_id}")

                prompt_box = page.locator(sels["prompt_input"]).first
                if not await prompt_box.is_visible(timeout=5000):
                    raise BrowserSelectorError("prompt_input selector not found")
                await prompt_box.fill(request["visual_prompt"])

                submit_btn = page.locator(sels["submit_button"]).first
                await submit_btn.click()
                # Bounded wait with jitter for UI job registration
                await asyncio.sleep(2.0 + random.uniform(0.2, 0.8))
                job_id = page.url.rstrip("/").split("/")[-1] or f"browser-{self.provider_id}"
                return {"job_id": job_id, "status": "submitted", "provider": self.provider_id}
            finally:
                await ctx.close()

    async def get_generation_status(self, job_id: str) -> Dict[str, Any]:
        return {"job_id": job_id, "status": "pending"}

    async def download_result(self, job_id: str, destination: str) -> str:
        raise NotImplementedError("Override download_result for specific verified provider")

    async def cancel_generation(self, job_id: str) -> bool:
        return False


def compute_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
