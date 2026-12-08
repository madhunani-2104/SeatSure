import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from slowapi.errors import RateLimitExceeded

from app.api.routes import assistant, auth, bookings, events, groups, holds, waitlist
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import SeatSureError
from app.seed import seed_demo_data
from app.services.expiry_worker import run_expiry_worker
from app.core.rate_limiting import assistant_limiter, limiter
from app.core.rate_limiting import validate_shared_rate_limit_storage

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run safe idempotent demo seed and manage background hold-expiry worker."""
    settings = get_settings()
    demo_password = settings.validate_demo_seed_config()
    if settings.auto_seed_demo_data:
        with SessionLocal() as db:
            summary = seed_demo_data(db, demo_password=demo_password)
        logger.info("Startup demo seed check complete: %s", summary)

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
    settings.validate_production_config()
    validate_shared_rate_limit_storage()
    application = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        lifespan=lifespan,
    )
    application.state.limiter = limiter
    application.state.assistant_limiter = assistant_limiter

    @application.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(_: Request, __: RateLimitExceeded) -> JSONResponse:
        headers = {"Retry-After": "60"}
        return JSONResponse(
            status_code=429,
            content={
                "detail": "Rate limit exceeded. Please try again later.",
                "error_code": "RATE_LIMIT_EXCEEDED",
            },
            headers=headers,
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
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
    application.include_router(groups.router, prefix=settings.api_v1_prefix)
    application.include_router(waitlist.router, prefix=settings.api_v1_prefix)
    application.include_router(assistant.router, prefix=settings.api_v1_prefix)

    return application


app = create_app()
