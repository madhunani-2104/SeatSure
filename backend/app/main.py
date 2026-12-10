import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import assistant, auth, bookings, events, holds
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import SeatSureError
from app.seed import seed_demo_data
from app.services.expiry_worker import run_expiry_worker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run safe idempotent demo seed and manage background hold-expiry worker."""
    settings = get_settings()
    if settings.auto_seed_demo_data:
        try:
            with SessionLocal() as db:
                summary = seed_demo_data(db)
            logger.info("Startup demo seed check complete: %s", summary)
        except Exception:
            logger.exception("Startup demo seed check failed")

    stop_event = asyncio.Event()
    worker_task: asyncio.Task | None = None

    if settings.enable_expiry_worker:
        worker_task = asyncio.create_task(
            run_expiry_worker(settings.expiry_worker_interval_seconds, stop_event)
        )
    try:
        yield
    finally:
        stop_event.set()
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    """Construct and configure the SeatSure FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_origin_regex=r"https://seat-sure-six(?:-[a-z0-9-]+)?\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(SeatSureError)
    async def seatsure_error_handler(
        _: Request, exc: SeatSureError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @application.get("/health", tags=["Health"])
    def healthcheck() -> dict[str, str]:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}

    application.include_router(auth.router, prefix=settings.api_v1_prefix)
    application.include_router(events.router, prefix=settings.api_v1_prefix)
    application.include_router(holds.router, prefix=settings.api_v1_prefix)
    application.include_router(bookings.router, prefix=settings.api_v1_prefix)
    application.include_router(assistant.router, prefix=settings.api_v1_prefix)

    return application


app = create_app()
