from __future__ import annotations

from uuid import uuid4

from shift_handoff.export_formatter import (
    format_json_briefing,
    format_markdown_briefing,
)
from shift_handoff.schemas import HandoffRecord


def test_format_markdown_briefing_renders_entries_and_indents_multiline_summaries() -> None:
    entries = [
        HandoffRecord(
            id=str(uuid4()),
            author_id="bob",
            timestamp="2026-12-14T08:00:00.000000Z",
            severity="info",
            summary="Completed nightly DB vacuum.",
        ),
        HandoffRecord(
            id=str(uuid4()),
            author_id="alice",
            timestamp="2026-12-14T10:15:00.000000Z",
            severity="critical",
            summary="Payment webhook retries spiking.\r\nCheck dead-letter queue before deploying.",
        ),
    ]

    rendered = format_markdown_briefing(
        entries,
        since="2026-12-13T10:30:00.000000Z",
        until="2026-12-14T10:30:00.000000Z",
    )

    expected = (
        "# Shift Handoff Briefing\n\n"
        "**Period:** 2026-12-13T10:30:00.000000Z to 2026-12-14T10:30:00.000000Z\n"
        "**Total handoffs:** 2\n\n"
        "- **[INFO]** `2026-12-14T08:00:00.000000Z` (bob): Completed nightly DB vacuum.\n"
        "- **[CRITICAL]** `2026-12-14T10:15:00.000000Z` (alice): Payment webhook retries spiking.\n"
        "  Check dead-letter queue before deploying.\n"
    )
    assert rendered == expected


def test_format_markdown_briefing_empty_window_structure() -> None:
    rendered = format_markdown_briefing(
        [],
        since="2026-12-13T10:30:00.000000Z",
        until="2026-12-14T10:30:00.000000Z",
    )
    expected = (
        "# Shift Handoff Briefing\n\n"
        "**Period:** 2026-12-13T10:30:00.000000Z to 2026-12-14T10:30:00.000000Z\n"
        "**Total handoffs:** 0\n\n"
        "No handoffs recorded in this period.\n"
    )
    assert rendered == expected


def test_format_json_briefing_populated_and_empty_window() -> None:
    record = HandoffRecord(
        id=str(uuid4()),
        author_id="alice",
        timestamp="2026-12-14T09:00:00.000000Z",
        severity="warning",
        summary="Line 1\nLine 2",
    )

    populated = format_json_briefing(
        [record],
        since="2026-12-13T12:00:00.000000Z",
        until="2026-12-14T12:00:00.000000Z",
    )
    assert populated.title == "Shift Handoff Briefing"
    assert populated.period.since == "2026-12-13T12:00:00.000000Z"
    assert populated.period.until == "2026-12-14T12:00:00.000000Z"
    assert populated.count == 1
    assert populated.handoffs == [record]
    assert populated.handoffs[0].summary == "Line 1\nLine 2"

    empty = format_json_briefing(
        [],
        since="2026-12-13T12:00:00.000000Z",
        until="2026-12-14T12:00:00.000000Z",
    )
    assert empty.count == 0
    assert empty.handoffs == []
