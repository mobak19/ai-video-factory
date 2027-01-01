"""Authorized Telegram Bot remote control and notification service."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.database.session import AsyncSessionLocal
from app.models.enums import SystemMode
from app.models.models import ErrorRecord, Project, Provider
from app.services.system_service import generate_daily_report, get_local_disk_stats, set_system_mode

logger = logging.getLogger(__name__)


def is_chat_authorized(chat_id: int) -> bool:
    """Verify Telegram chat_id against TELEGRAM_ALLOWED_CHAT_IDS."""
    allowed = get_settings().allowed_telegram_chats
    return chat_id in allowed


async def send_telegram_message(text: str, level: str = "INFO", chat_id: Optional[int] = None) -> bool:
    """Send a notification to authorized Telegram chat(s), respecting level filters."""
    cfg = get_settings()
    if level.upper() not in cfg.notify_levels:
        return False
    if not cfg.TELEGRAM_BOT_TOKEN:
        logger.info("Telegram skipped (no token): %s", redact_secrets(text)[:120])
        return False

    targets = [chat_id] if chat_id is not None else cfg.allowed_telegram_chats
    if not targets:
        return False

    safe_text = redact_secrets(text)[:4000]
    url = f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=15) as client:
        for cid in targets:
            await client.post(url, json={"chat_id": cid, "text": safe_text})
    return True


async def handle_telegram_command(chat_id: int, text: str) -> str:
    """Process an incoming Telegram command from an authorized user."""
    if not is_chat_authorized(chat_id):
        logger.warning("Unauthorized Telegram access attempt from chat_id=%s", chat_id)
        return "Unauthorized."

    parts = text.strip().split()
    cmd = parts[0].lower() if parts else "/help"
    args = parts[1:]

    if cmd in {"/start", "/help"}:
        return (
            "AI Video Factory Commands:\n"
            "/status /health /queue /current /credits /providers /storage\n"
            "/errors /report /history /pause /resume /stop\n"
            "/retry PROJECT_ID | /skip PROJECT_ID | /regenerate PROJECT_ID SCENE\n"
            "/publish PROJECT_ID | /settings"
        )

    async with AsyncSessionLocal() as db:
        if cmd in {"/status", "/report"}:
            rep = await generate_daily_report(db)
            return (
                f"VIDEO FACTORY REPORT ({rep['date']})\n"
                f"Mode: {rep['system_mode']}\n"
                f"Projects started: {rep['projects_started']} | Completed: {rep['projects_completed']}\n"
                f"Published: {rep['videos_published']} | Queued jobs: {rep['queued_jobs']}\n"
                f"Unresolved errors: {rep['unresolved_errors']}\n"
                f"Disk used: {rep['disk']['used_percent']}%\n"
                f"Next run: {rep['next_scheduled_run']}"
            )
        if cmd == "/health":
            disk = get_local_disk_stats()
            return f"Backend: OK | Disk: {disk['used_percent']}% ({disk['free_gb']} GB free)"
        if cmd == "/providers":
            provs = (await db.execute(select(Provider))).scalars().all()
            if not provs:
                return "No providers configured."
            return "\n".join(f"- {p.name}: {p.health_status} (enabled={p.enabled})" for p in provs)
        if cmd == "/errors":
            errs = (await db.execute(select(ErrorRecord).where(ErrorRecord.resolved.is_(False)).limit(10))).scalars().all()
            if not errs:
                return "No unresolved errors."
            return "\n".join(f"- [{e.error_category}] {e.message[:100]}" for e in errs)
        if cmd == "/pause":
            await set_system_mode(db, SystemMode.PAUSED, actor=f"telegram:{chat_id}", reason="Telegram /pause")
            await db.commit()
            return "System PAUSED. Running jobs will finish safely."
        if cmd == "/resume":
            await set_system_mode(db, SystemMode.RUNNING, actor=f"telegram:{chat_id}", reason="Telegram /resume")
            await db.commit()
            return "System RESUMED."
        if cmd == "/stop":
            await set_system_mode(db, SystemMode.STOPPING, actor=f"telegram:{chat_id}", reason="Telegram /stop")
            await db.commit()
            return "Graceful shutdown requested."
        if cmd == "/storage":
            disk = get_local_disk_stats()
            return f"Local disk: {disk['used_gb']}/{disk['total_gb']} GB ({disk['used_percent']}%)"
        if cmd == "/settings":
            cfg = get_settings()
            return (
                f"Timezone: {cfg.TIMEZONE}\nSchedule: {cfg.SCHEDULE_TIME}\n"
                f"Target Duration: {cfg.TARGET_VIDEO_DURATION}s\n"
                f"Visibility: {cfg.YOUTUBE_VISIBILITY}\nAuto-publish: {cfg.AUTO_PUBLISH_ENABLED}\n"
                f"Allow Paid: {cfg.ALLOW_PAID_SERVICES}"
            )

    return f"Command {cmd} acknowledged."
