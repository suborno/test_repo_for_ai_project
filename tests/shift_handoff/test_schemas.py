from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from shift_handoff.schemas import HandoffCreateRequest


def test_create_request_trims_and_accepts_boundary_lengths() -> None:
    author_100 = "a" * 100
    summary_1000 = "s" * 1000
    req = HandoffCreateRequest(
        author_id=f"  {author_100}  ",
        severity="warning",
        summary=f"\n{summary_1000}\t",
    )

    assert req.author_id == author_100
    assert req.summary == summary_1000
    assert req.severity == "warning"
    assert req.timestamp is None


@pytest.mark.parametrize(
    "payload",
    [
        {"author_id": "", "severity": "info", "summary": "ok"},
        {"author_id": "   ", "severity": "info", "summary": "ok"},
        {"author_id": "a" * 101, "severity": "info", "summary": "ok"},
        {"author_id": "alice", "severity": "info", "summary": ""},
        {"author_id": "alice", "severity": "info", "summary": "\n\t  "},
        {"author_id": "alice", "severity": "info", "summary": "s" * 1001},
        {"author_id": 123, "severity": "info", "summary": "ok"},
        {"author_id": "alice", "severity": "info", "summary": True},
        {"author_id": "alice", "severity": "info", "summary": "ok", "timestamp": 1700000000},
        {"author_id": "alice", "severity": "info", "summary": "ok", "extra": "nope"},
        {"author_id": "alice", "severity": "INFO", "summary": "ok"},
        {"author_id": "alice", "severity": "Warning", "summary": "ok"},
        {"author_id": "alice", "severity": "urgent", "summary": "ok"},
        {"author_id": "alice", "severity": "", "summary": "ok"},
        {"author_id": "alice", "severity": None, "summary": "ok"},
    ],
)
def test_create_request_rejects_extra_fields_strict_types_and_whitespace(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        HandoffCreateRequest(**payload)


def test_create_request_timestamp_normalization_and_naive_rejection() -> None:
    req = HandoffCreateRequest(
        author_id="alice",
        severity="critical",
        summary="Check replication lag\nLine 2",
        timestamp="2026-12-14T16:00:00+05:30",
    )
    assert req.timestamp == "2026-12-14T10:30:00.000000Z"
    assert req.summary == "Check replication lag\nLine 2"

    with pytest.raises(ValidationError):
        HandoffCreateRequest(
            author_id="alice",
            severity="info",
            summary="ok",
            timestamp="2026-12-14T10:30:00",
        )
