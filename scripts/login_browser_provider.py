"""Launch Playwright in headed mode so the user can manually authenticate a browser provider."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import yaml
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings


async def main() -> None:
    provider_id = sys.argv[1] if len(sys.argv) > 1 else "google_flow"
    yaml_path = ROOT / "providers" / f"{provider_id}.yaml"
    if not yaml_path.exists():
        print(f"Selector config not found: {yaml_path}")
        sys.exit(1)

    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    url = cfg["base_url"]
    profile_dir = Path(get_settings().BROWSER_PROFILES_DIR) / provider_id
    profile_dir.mkdir(parents=True, exist_ok=True)

    print(f"Opening headed Chromium for '{provider_id}' at {url}")
    print(f"Profile will be saved to: {profile_dir}")
    print("Log in manually, verify your session, then close the browser window when done.")

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(url)
        await ctx.wait_for_event("close", timeout=0)


if __name__ == "__main__":
    asyncio.run(main())
