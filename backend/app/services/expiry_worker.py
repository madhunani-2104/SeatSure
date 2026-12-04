import asyncio
import logging

from app.core.database import SessionLocal
from app.services.inventory import expire_stale_holds

logger = logging.getLogger("seatsure.expiry_worker")


async def run_expiry_worker(
    interval_seconds: int, stop_event: asyncio.Event
) -> None:
    """Periodically release expired seat holds in the background."""
    while not stop_event.is_set():
        try:
            def _sweep() -> int:
                with SessionLocal() as db:
                    return expire_stale_holds(db)

            expired_count = await asyncio.to_thread(_sweep)
            if expired_count > 0:
                logger.info("Expired %d stale seat hold(s).", expired_count)
        except Exception as exc:  # pragma: no cover - defensive worker resilience
            logger.warning("Hold expiry worker sweep failed: %s", exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            continue
