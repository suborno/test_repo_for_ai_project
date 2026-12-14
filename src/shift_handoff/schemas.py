from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from shift_handoff.validators import format_utc_timestamp, parse_utc_timestamp

Severity = Literal["info", "warning", "critical"]
ExportFormat = Literal["markdown", "json"]


class ErrorDetail(BaseModel):
    field: str
    reason: str


class ErrorResponse(BaseModel):
    error: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class HandoffCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author_id: StrictStr
    severity: Severity
    summary: StrictStr
    timestamp: StrictStr | None = None

    @field_validator("author_id")
    @classmethod
    def validate_author_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("author_id must not be empty or whitespace-only")
        if len(trimmed) > 100:
            raise ValueError("author_id must be at most 100 characters")
        return trimmed

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("summary must not be empty or whitespace-only")
        if len(trimmed) > 1000:
            raise ValueError("summary must be at most 1000 characters")
        return trimmed

    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, value: str | None) -> str | None:
        if value is None:
            return None
        dt = parse_utc_timestamp(value, "timestamp")
        return format_utc_timestamp(dt)


class HandoffRecord(BaseModel):
    id: str
    author_id: str
    timestamp: str
    severity: Severity
    summary: str


class HandoffListResponse(BaseModel):
    items: list[HandoffRecord]
    count: int
    limit: int


class ExportPeriod(BaseModel):
    since: str
    until: str


class HandoffExportResponse(BaseModel):
    title: str = "Shift Handoff Briefing"
    period: ExportPeriod
    count: int
    handoffs: list[HandoffRecord]
