"""Watchdog and self-healing monitor: lease recovery, circuit breakers, disk guard."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.database.session import AsyncSessionLocal
from app.models.enums import CircuitState, ProviderHealth
from app.models.models import Provider
from app.services.job_service import recover_expired_leases
from app.services.system_service import get_local_disk_stats
from workers.telegram_bot import send_telegram_message

logger = logging.getLogger(__name__)


async def run_watchdog_tick() -> dict:
    """Run one watchdog health and recovery cycle."""
    async with AsyncSessionLocal() as db:
        recovered = await recover_expired_leases(db)

        # Half-open circuit breakers whose cooldown has expired
        now = datetime.now(timezone.utc)
        providers = (
            await db.execute(
                select(Provider).where(
                    Provider.circuit_state == CircuitState.OPEN.value,
                    Provider.cooldown_until.is_not(None),
                    Provider.cooldown_until <= now,
                )
            )
        ).scalars().all()

        reopened = []
        for p in providers:
            p.circuit_state = CircuitState.HALF_OPEN.value
            p.health_status = ProviderHealth.DEGRADED.value
            reopened.append(p.name)

        await db.commit()

    disk = get_local_disk_stats()
    if disk["critical"]:
        await send_telegram_message(
            f"CRITICAL: Local disk usage at {disk['used_percent']}% ({disk['free_gb']} GB free)",
            level="CRITICAL",
        )
    elif disk["warning"]:
        await send_telegram_message(
            f"WARNING: Local disk usage at {disk['used_percent']}%",
            level="WARNING",
        )

    if recovered:
        logger.warning("Watchdog recovered %d expired job leases", len(recovered))

    return {
        "recovered_jobs": [str(x) for x in recovered],
        "half_open_providers": reopened,
        "disk": disk,
    }


if __name__ == "__main__":
    async def _loop():
        while True:
            try:
                await run_watchdog_tick()
            except Exception as exc:
                logger.exception("Watchdog tick failed: %s", exc)
            await asyncio.sleep(60)

    asyncio.run(_loop())
