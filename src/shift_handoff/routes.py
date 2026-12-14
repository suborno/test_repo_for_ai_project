from __future__ import annotations

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse

from shift_handoff.repository import HandoffRepository
from shift_handoff.schemas import (
    HandoffCreateRequest,
    HandoffExportResponse,
    HandoffListResponse,
    HandoffRecord,
    HealthResponse,
)
from shift_handoff.service import HandoffService


def build_router(service: HandoffService, repository: HandoffRepository) -> APIRouter:
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
    def get_health() -> HealthResponse:
        repository.check_health()
        return HealthResponse(status="ok")

    @router.post("/handoffs", response_model=HandoffRecord, status_code=status.HTTP_201_CREATED)
    def create_handoff(payload: HandoffCreateRequest) -> HandoffRecord:
        return service.create_handoff(payload)

    @router.get("/handoffs", response_model=HandoffListResponse, status_code=status.HTTP_200_OK)
    def list_handoffs(
        since: str | None = Query(default=None),
        until: str | None = Query(default=None),
        severity: str | None = Query(default=None),
        limit: str | None = Query(default=None),
    ) -> HandoffListResponse:
        return service.list_handoffs(
            since=since,
            until=until,
            severity=severity,
            limit=limit,
        )

    @router.get("/handoffs/export", status_code=status.HTTP_200_OK)
    def export_handoffs(
        format: str | None = Query(default=None),
        since: str | None = Query(default=None),
        until: str | None = Query(default=None),
        hours: str | None = Query(default=None),
        severity: str | None = Query(default=None),
    ) -> Response:
        resolved_format, body = service.export_briefing(
            export_format=format,
            since=since,
            until=until,
            hours=hours,
            severity=severity,
        )
        if resolved_format == "markdown":
            assert isinstance(body, str)
            return PlainTextResponse(
                content=body,
                status_code=status.HTTP_200_OK,
                media_type="text/markdown",
            )
        assert isinstance(body, HandoffExportResponse)
        return JSONResponse(
            content=body.model_dump(),
            status_code=status.HTTP_200_OK,
        )

    return router
