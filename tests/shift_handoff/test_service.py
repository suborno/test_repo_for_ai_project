from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import pytest

from shift_handoff.errors import DomainValidationError
from shift_handoff.repository import HandoffRepository
from shift_handoff.schemas import HandoffCreateRequest, HandoffExportResponse
from shift_handoff.service import HandoffService


def test_service_create_uses_injected_clock_and_generates_distinct_uuidv4s(
    repository: HandoffRepository,
    fixed_now: datetime,
) -> None:
    svc = HandoffService(repository=repository, clock=lambda: fixed_now)
    payload = HandoffCreateRequest(
        author_id="alice",
        severity="warning",
        summary="Check disk usage on worker-2",
    )

    first = svc.create_handoff(payload)
    second = svc.create_handoff(payload)

    assert UUID(first.id).version == 4
    assert UUID(second.id).version == 4
    assert first.id != second.id
    assert first.timestamp == "2026-12-14T12:00:00.000000Z"


def test_service_default_clock_returns_utc_timestamp(repository: HandoffRepository) -> None:
    svc = HandoffService(repository=repository)
    before = datetime.now(timezone.utc)
    created = svc.create_handoff(
        HandoffCreateRequest(author_id="bob", severity="info", summary="All green")
    )
    after = datetime.now(timezone.utc)

    created_dt = datetime.fromisoformat(created.timestamp)
    assert before <= created_dt <= after


def test_service_list_and_export_delegate_validation_and_formatting(
    service: HandoffService,
) -> None:
    service.create_handoff(
        HandoffCreateRequest(
            author_id="alice",
            severity="info",
            summary="Older",
            timestamp="2026-12-14T08:00:00Z",
        )
    )
    service.create_handoff(
        HandoffCreateRequest(
            author_id="bob",
            severity="critical",
            summary="Newer",
            timestamp="2026-12-14T09:00:00Z",
        )
    )

    res = service.list_handoffs(limit="10")
    assert res.count == 2
    assert res.limit == 10
    assert [item.summary for item in res.items] == ["Newer", "Older"]

    fmt_md, md_body = service.export_briefing(export_format="markdown")
    assert fmt_md == "markdown"
    assert isinstance(md_body, str)
    assert md_body.index("Older") < md_body.index("Newer")

    fmt_json, json_body = service.export_briefing(export_format="json", severity="critical")
    assert fmt_json == "json"
    assert isinstance(json_body, HandoffExportResponse)
    assert json_body.count == 1
    assert json_body.handoffs[0].summary == "Newer"

    with pytest.raises(DomainValidationError):
        service.list_handoffs(
            since="2026-12-14T10:00:00Z",
            until="2026-12-14T09:00:00Z",
        )
