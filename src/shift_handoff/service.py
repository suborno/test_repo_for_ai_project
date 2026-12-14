from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from uuid import uuid4

from shift_handoff.errors import DomainValidationError
from shift_handoff.export_formatter import (
    format_json_briefing,
    format_markdown_briefing,
)
from shift_handoff.repository import HandoffRepository
from shift_handoff.schemas import (
    ExportFormat,
    HandoffCreateRequest,
    HandoffExportResponse,
    HandoffListResponse,
    HandoffRecord,
)
from shift_handoff.validators import (
    format_utc_timestamp,
    parse_export_format,
    parse_limit,
    parse_optional_severity,
    parse_utc_timestamp,
    resolve_export_window,
)

Clock = Callable[[], datetime]


def _default_clock() -> datetime:
    return datetime.now(timezone.utc)


class HandoffService:
    def __init__(self, repository: HandoffRepository, clock: Clock | None = None) -> None:
        self.repository = repository
        self.clock: Clock = clock if clock is not None else _default_clock

    def create_handoff(self, payload: HandoffCreateRequest) -> HandoffRecord:
        timestamp = (
            payload.timestamp
            if payload.timestamp is not None
            else format_utc_timestamp(self.clock())
        )
        record = HandoffRecord(
            id=str(uuid4()),
            author_id=payload.author_id,
            timestamp=timestamp,
            severity=payload.severity,
            summary=payload.summary,
        )
        return self.repository.insert(record)

    def list_handoffs(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        severity: str | None = None,
        limit: str | None = None,
    ) -> HandoffListResponse:
        parsed_limit = parse_limit(limit)
        parsed_severity = parse_optional_severity(severity)
        since_dt = parse_utc_timestamp(since, "since") if since is not None else None
        until_dt = parse_utc_timestamp(until, "until") if until is not None else None

        if since_dt is not None and until_dt is not None and since_dt > until_dt:
            raise DomainValidationError(
                [{"field": "since", "reason": "since must be less than or equal to until"}]
            )

        items = self.repository.list_handoffs(
            since=format_utc_timestamp(since_dt) if since_dt is not None else None,
            until=format_utc_timestamp(until_dt) if until_dt is not None else None,
            severity=parsed_severity,
            limit=parsed_limit,
            ascending=False,
        )
        return HandoffListResponse(items=items, count=len(items), limit=parsed_limit)

    def export_briefing(
        self,
        *,
        export_format: str | None = None,
        since: str | None = None,
        until: str | None = None,
        hours: str | None = None,
        severity: str | None = None,
    ) -> tuple[ExportFormat, str | HandoffExportResponse]:
        resolved_format = parse_export_format(export_format)
        parsed_severity = parse_optional_severity(severity)
        since_dt, until_dt = resolve_export_window(
            since=since,
            until=until,
            hours=hours,
            now_utc=self.clock(),
        )
        since_iso = format_utc_timestamp(since_dt)
        until_iso = format_utc_timestamp(until_dt)

        handoffs = self.repository.list_handoffs(
            since=since_iso,
            until=until_iso,
            severity=parsed_severity,
            limit=None,
            ascending=True,
        )
        if resolved_format == "markdown":
            return (
                "markdown",
                format_markdown_briefing(handoffs, since=since_iso, until=until_iso),
            )
        return (
            "json",
            format_json_briefing(handoffs, since=since_iso, until=until_iso),
        )
