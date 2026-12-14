from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from shift_handoff.config import Settings, load_settings
from shift_handoff.errors import register_exception_handlers
from shift_handoff.repository import HandoffRepository
from shift_handoff.routes import build_router
from shift_handoff.service import Clock, HandoffService


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    resolved_settings = settings if settings is not None else load_settings()
    repository = HandoffRepository(
        db_path=resolved_settings.db_path,
        busy_timeout_ms=resolved_settings.sqlite_busy_timeout_ms,
    )
    service = HandoffService(repository=repository, clock=clock)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        repository.initialize()
        yield

    application = FastAPI(
        title="Shift Handoff Log",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_exception_handlers(application)
    application.include_router(build_router(service=service, repository=repository))
    return application


app = create_app()
