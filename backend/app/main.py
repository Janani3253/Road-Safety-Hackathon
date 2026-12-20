import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.routers import (
    assessments,
    auth,
    coordination,
    health,
    hospitals,
    incidents,
    maps,
    matching,
    realtime,
    sms,
    status,
    telephony,
    verification,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_event = asyncio.Event()
    worker_task = None
    if settings.database_url is not None:
        from app.workers.incident_escalation import run_background_worker

        worker_task = asyncio.create_task(
            run_background_worker(
                settings.background_worker_poll_seconds,
                stop_event,
            )
        )
    try:
        yield
    finally:
        if worker_task is not None:
            stop_event.set()
            await worker_task


api_app = FastAPI(
    title="RescuePulse AI API",
    description="RescuePulse AI incident management API.",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

register_exception_handlers(api_app)
api_app.include_router(health.router)
api_app.include_router(auth.router, prefix="/api/v1")
api_app.include_router(status.router, prefix="/api/v1")
api_app.include_router(incidents.router, prefix="/api/v1")
api_app.include_router(verification.router, prefix="/api/v1")
api_app.include_router(assessments.router, prefix="/api/v1")
api_app.include_router(matching.router, prefix="/api/v1")
api_app.include_router(coordination.router, prefix="/api/v1")
api_app.include_router(realtime.router, prefix="/api/v1")
api_app.include_router(maps.router, prefix="/api/v1")
api_app.include_router(telephony.router, prefix="/api/v1")
api_app.include_router(hospitals.router, prefix="/api/v1")
api_app.include_router(sms.router, prefix="/api/v1")

app = CORSMiddleware(
    app=api_app,
    allow_origins=settings.allowed_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

