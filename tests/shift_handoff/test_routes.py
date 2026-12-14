from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient


class TestHealthRoute:
    def test_health_returns_200_ok(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_health_returns_503_on_sqlite_operational_error(
        self,
        client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def _fail(*_args: object, **_kwargs: object) -> sqlite3.Connection:
            raise sqlite3.OperationalError("unable to open database file")

        monkeypatch.setattr(sqlite3, "connect", _fail)
        resp = client.get("/health")
        assert resp.status_code == 503
        assert resp.json()["error"] == "storage_unavailable"


class TestCreateHandoffRoute:
    def test_create_valid_handoff_returns_201_and_uuidv4(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
    ) -> None:
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "  alice  ",
                "severity": "warning",
                "summary": "  Cache warm-up job retried twice; monitor Redis memory.  ",
                "timestamp": "2026-12-14T10:30:00Z",
            },
        )

        assert resp.status_code == 201
        body = resp.json()
        parsed_uuid = UUID(body["id"])
        assert parsed_uuid.version == 4
        assert body["id"] == str(parsed_uuid)
        assert body["author_id"] == "alice"
        assert body["timestamp"] == "2026-12-14T10:30:00.000000Z"
        assert body["severity"] == "warning"
        assert body["summary"] == "Cache warm-up job retried twice; monitor Redis memory."
        assert count_rows() == 1

    def test_create_omitted_timestamp_defaults_to_server_utc(
        self,
        client: TestClient,
    ) -> None:
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "bob",
                "severity": "info",
                "summary": "Completed routine maintenance window.",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["timestamp"] == "2026-12-14T12:00:00.000000Z"
        assert body["timestamp"].endswith("Z")

    def test_create_normalizes_non_utc_offset_to_utc(self, client: TestClient) -> None:
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "alice",
                "severity": "info",
                "summary": "Offset conversion check",
                "timestamp": "2026-12-14T16:00:00+05:30",
            },
        )
        assert resp.status_code == 201
        assert resp.json()["timestamp"] == "2026-12-14T10:30:00.000000Z"

    def test_create_duplicate_submissions_produce_distinct_ids(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
    ) -> None:
        payload = {
            "author_id": "alice",
            "severity": "warning",
            "summary": "Identical payload submitted twice",
            "timestamp": "2026-12-14T10:30:00Z",
        }
        first = client.post("/handoffs", json=payload)
        second = client.post("/handoffs", json=payload)

        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] != second.json()["id"]
        assert count_rows() == 2

    def test_create_boundary_lengths_100_author_and_1000_summary_succeed(
        self,
        client: TestClient,
    ) -> None:
        author_100 = "u" * 100
        summary_1000 = "x" * 1000
        resp = client.post(
            "/handoffs",
            json={
                "author_id": author_100,
                "severity": "info",
                "summary": summary_1000,
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["author_id"] == author_100
        assert body["summary"] == summary_1000

    def test_create_preserves_multiline_unicode_and_markdown_chars(
        self,
        client: TestClient,
    ) -> None:
        multiline_summary = "Line 1: # Heading & *markdown*\n- Bullet item\nUnicode check: cafe — Δ"
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "sre-oncall",
                "severity": "critical",
                "summary": multiline_summary,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["summary"] == multiline_summary

    @pytest.mark.parametrize("missing_field", ["author_id", "severity", "summary"])
    def test_create_missing_required_fields_returns_400_no_partial_row(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
        missing_field: str,
    ) -> None:
        payload: dict[str, Any] = {
            "author_id": "alice",
            "severity": "info",
            "summary": "Valid summary",
        }
        payload.pop(missing_field)

        resp = client.post("/handoffs", json=payload)
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] == "validation_error"
        assert any(d["field"] == missing_field for d in body["details"])
        assert count_rows() == 0

    @pytest.mark.parametrize(
        "bad_payload",
        [
            {"author_id": "", "severity": "info", "summary": "Valid"},
            {"author_id": "   ", "severity": "info", "summary": "Valid"},
            {"author_id": "a" * 101, "severity": "info", "summary": "Valid"},
            {"author_id": "alice", "severity": "info", "summary": ""},
            {"author_id": "alice", "severity": "info", "summary": "\n\t  "},
            {"author_id": "alice", "severity": "info", "summary": "s" * 1001},
        ],
    )
    def test_create_rejects_empty_whitespace_and_overlength_fields(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
        bad_payload: dict[str, Any],
    ) -> None:
        resp = client.post("/handoffs", json=bad_payload)
        assert resp.status_code == 400
        assert resp.json()["error"] == "validation_error"
        assert count_rows() == 0

    @pytest.mark.parametrize(
        "bad_body",
        [
            {"author_id": 123, "severity": "info", "summary": "Valid"},
            {"author_id": "alice", "severity": "info", "summary": True},
            {"author_id": "alice", "severity": None, "summary": "Valid"},
            [],
            {
                "author_id": "alice",
                "severity": "info",
                "summary": "Valid",
                "extra": "unexpected",
            },
            {
                "author_id": "alice",
                "severity": "info",
                "summary": "Valid",
                "timestamp": "2026-12-14T10:30:00",
            },
            {
                "author_id": "alice",
                "severity": "info",
                "summary": "Valid",
                "timestamp": "2026-12-14",
            },
            {
                "author_id": "alice",
                "severity": "info",
                "summary": "Valid",
                "timestamp": "not-a-date",
            },
        ],
    )
    def test_create_rejects_wrong_types_extra_fields_naive_ts_and_malformed_json(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
        bad_body: Any,
    ) -> None:
        resp = client.post("/handoffs", json=bad_body)
        assert resp.status_code == 400
        assert resp.json()["error"] == "validation_error"
        assert count_rows() == 0

        malformed = client.post(
            "/handoffs",
            content='{"author_id": "alice",',
            headers={"Content-Type": "application/json"},
        )
        assert malformed.status_code == 400
        assert malformed.json()["error"] == "invalid_json"
        assert count_rows() == 0

    @pytest.mark.parametrize("severity", ["info", "warning", "critical"])
    def test_create_accepts_all_valid_severities(
        self,
        client: TestClient,
        severity: str,
    ) -> None:
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "alice",
                "severity": severity,
                "summary": f"Testing {severity} severity",
            },
        )
        assert resp.status_code == 201
        assert resp.json()["severity"] == severity

    @pytest.mark.parametrize("bad_severity", ["urgent", "INFO", "Warning", "", None, 1])
    def test_create_rejects_invalid_severity_values(
        self,
        client: TestClient,
        count_rows: Callable[[], int],
        bad_severity: Any,
    ) -> None:
        resp = client.post(
            "/handoffs",
            json={
                "author_id": "alice",
                "severity": bad_severity,
                "summary": "Invalid severity check",
            },
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] == "validation_error"
        assert any(d["field"] == "severity" for d in body["details"])
        assert count_rows() == 0


class TestListHandoffsRoute:
    def test_list_empty_db_returns_empty_envelope(self, client: TestClient) -> None:
        resp = client.get("/handoffs")
        assert resp.status_code == 200
        assert resp.json() == {"items": [], "count": 0, "limit": 50}

    def test_list_default_limit_50_and_newest_first_with_seq_tiebreaker(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        # Insert two entries at the exact same latest timestamp to verify seq DESC tie-breaker
        for idx in range(53):
            make_handoff(
                author_id=f"user-{idx}",
                severity="info",
                summary=f"entry-{idx}",
                timestamp=f"2026-12-14T00:{idx:02d}:00Z",
            )
        tie_first = make_handoff(
            author_id="tie-1",
            severity="warning",
            summary="tie-first",
            timestamp="2026-12-14T02:00:00Z",
        )
        tie_second = make_handoff(
            author_id="tie-2",
            severity="critical",
            summary="tie-second",
            timestamp="2026-12-14T02:00:00Z",
        )

        resp = client.get("/handoffs")
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] == 50
        assert body["limit"] == 50
        assert len(body["items"]) == 50
        assert body["items"][0]["id"] == tie_second["id"]
        assert body["items"][1]["id"] == tie_first["id"]
        assert body["items"][2]["summary"] == "entry-52"
        assert body["items"][-1]["summary"] == "entry-5"

    def test_list_custom_limit_boundaries_and_invalid_limits(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        for idx in range(12):
            make_handoff(summary=f"row-{idx}", timestamp=f"2026-12-14T01:{idx:02d}:00Z")

        for valid_limit, expected_count in ((1, 1), (10, 10), (200, 12)):
            resp = client.get(f"/handoffs?limit={valid_limit}")
            assert resp.status_code == 200
            body = resp.json()
            assert body["limit"] == valid_limit
            assert body["count"] == expected_count
            assert len(body["items"]) == expected_count

        for invalid_limit in ("0", "-1", "201", "abc", "true", "10.5"):
            bad_resp = client.get(f"/handoffs?limit={invalid_limit}")
            assert bad_resp.status_code == 400
            bad_body = bad_resp.json()
            assert bad_body["error"] == "validation_error"
            assert any(d["field"] == "limit" for d in bad_body["details"])

    def test_list_filter_by_severity_and_combined_filters(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        make_handoff(severity="info", summary="i1", timestamp="2026-12-14T08:00:00Z")
        make_handoff(severity="warning", summary="w1", timestamp="2026-12-14T09:00:00Z")
        make_handoff(severity="critical", summary="c1", timestamp="2026-12-14T09:30:00Z")
        make_handoff(severity="warning", summary="w2", timestamp="2026-12-14T10:00:00Z")
        make_handoff(severity="critical", summary="c2", timestamp="2026-12-14T11:00:00Z")

        warn_resp = client.get("/handoffs?severity=warning")
        assert warn_resp.status_code == 200
        assert [item["summary"] for item in warn_resp.json()["items"]] == ["w2", "w1"]

        combo_resp = client.get(
            "/handoffs?severity=critical&since=2026-12-14T09:00:00Z&until=2026-12-14T10:00:00Z"
        )
        assert combo_resp.status_code == 200
        assert [item["summary"] for item in combo_resp.json()["items"]] == ["c1"]

    @pytest.mark.parametrize("bad_severity", ["urgent", "INFO", "Warning", ""])
    def test_list_rejects_invalid_severity_with_400(
        self,
        client: TestClient,
        bad_severity: str,
    ) -> None:
        resp = client.get(f"/handoffs?severity={bad_severity}")
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] == "validation_error"
        assert any(d["field"] == "severity" for d in body["details"])

    def test_list_time_window_inclusive_bounds_and_offset_normalization(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        make_handoff(summary="before", timestamp="2026-12-14T07:59:59Z")
        make_handoff(summary="exact-since", timestamp="2026-12-14T08:00:00Z")
        make_handoff(summary="middle", timestamp="2026-12-14T09:00:00Z")
        make_handoff(summary="exact-until", timestamp="2026-12-14T10:00:00Z")
        make_handoff(summary="after", timestamp="2026-12-14T10:00:01Z")

        inclusive = client.get(
            "/handoffs?since=2026-12-14T08:00:00Z&until=2026-12-14T10:00:00Z"
        )
        assert inclusive.status_code == 200
        assert [i["summary"] for i in inclusive.json()["items"]] == [
            "exact-until",
            "middle",
            "exact-since",
        ]

        # since == until exact point match
        point = client.get(
            "/handoffs?since=2026-12-14T09:00:00Z&until=2026-12-14T09:00:00Z"
        )
        assert point.status_code == 200
        assert [i["summary"] for i in point.json()["items"]] == ["middle"]

        # URL-encoded +05:30 offset (13:30+05:30 == 08:00Z, 15:30+05:30 == 10:00Z)
        offset_resp = client.get(
            "/handoffs?since=2026-12-14T13:30:00%2B05:30&until=2026-12-14T15:30:00%2B05:30"
        )
        assert offset_resp.status_code == 200
        assert [i["summary"] for i in offset_resp.json()["items"]] == [
            "exact-until",
            "middle",
            "exact-since",
        ]

    @pytest.mark.parametrize(
        "bad_query",
        [
            "since=not-a-date",
            "since=2026-12-14T10:00:00",
            "until=2026-12-14",
            "since=2026-12-14T10:00:00+05:30",  # unencoded '+' becomes space
            "since=2026-12-14T11:00:00Z&until=2026-12-14T10:00:00Z",
        ],
    )
    def test_list_invalid_time_params_unencoded_plus_and_inverted_range_return_400(
        self,
        client: TestClient,
        bad_query: str,
    ) -> None:
        resp = client.get(f"/handoffs?{bad_query}")
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] == "validation_error"
        assert isinstance(body["details"], list) and len(body["details"]) >= 1


class TestExportHandoffsRoute:
    def test_export_default_markdown_24h_chronological_order_and_seq_tiebreaker(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        # fixed_now is 2026-12-14T12:00:00Z -> default window [2026-12-13T12:00:00Z, 2026-12-14T12:00:00Z]
        make_handoff(
            author_id="old-user",
            severity="info",
            summary="Outside 24h window",
            timestamp="2026-12-13T11:59:59Z",
        )
        make_handoff(
            author_id="carol",
            severity="critical",
            summary="Later event",
            timestamp="2026-12-14T10:00:00Z",
        )
        make_handoff(
            author_id="alice",
            severity="info",
            summary="Tie first",
            timestamp="2026-12-14T08:00:00Z",
        )
        make_handoff(
            author_id="bob",
            severity="warning",
            summary="Tie second",
            timestamp="2026-12-14T08:00:00Z",
        )

        resp = client.get("/handoffs/export")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "text/markdown; charset=utf-8"

        expected = (
            "# Shift Handoff Briefing\n\n"
            "**Period:** 2026-12-13T12:00:00.000000Z to 2026-12-14T12:00:00.000000Z\n"
            "**Total handoffs:** 3\n\n"
            "- **[INFO]** `2026-12-14T08:00:00.000000Z` (alice): Tie first\n"
            "- **[WARNING]** `2026-12-14T08:00:00.000000Z` (bob): Tie second\n"
            "- **[CRITICAL]** `2026-12-14T10:00:00.000000Z` (carol): Later event\n"
        )
        assert resp.text == expected

    def test_export_has_no_50_row_cap(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        for idx in range(60):
            make_handoff(
                author_id="bulk",
                severity="info",
                summary=f"item-{idx}",
                timestamp=f"2026-12-14T01:{idx:02d}:00Z",
            )

        md_resp = client.get("/handoffs/export")
        assert md_resp.status_code == 200
        assert "**Total handoffs:** 60" in md_resp.text
        bullet_lines = [line for line in md_resp.text.splitlines() if line.startswith("- **[")]
        assert len(bullet_lines) == 60

        json_resp = client.get("/handoffs/export?format=json")
        assert json_resp.status_code == 200
        assert json_resp.json()["count"] == 60
        assert len(json_resp.json()["handoffs"]) == 60

    def test_export_window_variants_and_severity_filter(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        make_handoff(severity="info", summary="t-10h", timestamp="2026-12-14T02:00:00Z")
        make_handoff(severity="warning", summary="t-6h-bound", timestamp="2026-12-14T06:00:00Z")
        make_handoff(severity="critical", summary="t-2h", timestamp="2026-12-14T10:00:00Z")
        make_handoff(severity="critical", summary="t-now-bound", timestamp="2026-12-14T12:00:00Z")

        # hours=6 -> [06:00Z, 12:00Z] inclusive
        hours_resp = client.get("/handoffs/export?format=json&hours=6")
        assert hours_resp.status_code == 200
        assert [h["summary"] for h in hours_resp.json()["handoffs"]] == [
            "t-6h-bound",
            "t-2h",
            "t-now-bound",
        ]

        # explicit since/until with %2B05:30 offset (11:30+05:30 == 06:00Z, 15:30+05:30 == 10:00Z)
        explicit_resp = client.get(
            "/handoffs/export?format=json&since=2026-12-14T11:30:00%2B05:30&until=2026-12-14T15:30:00%2B05:30"
        )
        assert explicit_resp.status_code == 200
        assert [h["summary"] for h in explicit_resp.json()["handoffs"]] == [
            "t-6h-bound",
            "t-2h",
        ]

        # since-only -> [since, fixed_now] + severity=critical
        since_sev_resp = client.get(
            "/handoffs/export?format=json&since=2026-12-14T06:00:00Z&severity=critical"
        )
        assert since_sev_resp.status_code == 200
        assert [h["summary"] for h in since_sev_resp.json()["handoffs"]] == [
            "t-2h",
            "t-now-bound",
        ]

        # until-only -> [until - 24h, until]
        until_only_resp = client.get(
            "/handoffs/export?format=json&until=2026-12-14T06:00:00Z"
        )
        assert until_only_resp.status_code == 200
        assert [h["summary"] for h in until_only_resp.json()["handoffs"]] == [
            "t-10h",
            "t-6h-bound",
        ]

    def test_export_json_format_matches_schema_order_and_preserves_raw_newlines(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        second = make_handoff(
            author_id="bob",
            severity="critical",
            summary="Second\nLine B",
            timestamp="2026-12-14T10:00:00Z",
        )
        first = make_handoff(
            author_id="alice",
            severity="info",
            summary="First\nLine A",
            timestamp="2026-12-14T09:00:00Z",
        )

        resp = client.get("/handoffs/export?format=json")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/json")
        body = resp.json()
        assert body == {
            "title": "Shift Handoff Briefing",
            "period": {
                "since": "2026-12-13T12:00:00.000000Z",
                "until": "2026-12-14T12:00:00.000000Z",
            },
            "count": 2,
            "handoffs": [first, second],
        }
        assert body["handoffs"][0]["summary"] == "First\nLine A"

    def test_export_markdown_indents_multiline_summaries(
        self,
        client: TestClient,
        make_handoff: Callable[..., dict[str, Any]],
    ) -> None:
        make_handoff(
            author_id="alice",
            severity="warning",
            summary="Primary note\n- Sub-bullet preserved safely\nThird line",
            timestamp="2026-12-14T10:00:00Z",
        )

        resp = client.get("/handoffs/export")
        assert resp.status_code == 200
        assert (
            "- **[WARNING]** `2026-12-14T10:00:00.000000Z` (alice): Primary note\n"
            "  - Sub-bullet preserved safely\n"
            "  Third line\n"
        ) in resp.text

    @pytest.mark.parametrize(
        "bad_query",
        [
            "format=csv",
            "format=MARKDOWN",
            "format=",
            "hours=0",
            "hours=-5",
            "hours=NaN",
            "hours=inf",
            "hours=8761",
            "hours=abc",
            "hours=24&since=2026-12-14T08:00:00Z",
            "hours=24&until=2026-12-14T10:00:00Z",
            "since=2026-12-14T11:00:00Z&until=2026-12-14T10:00:00Z",
            "since=2026-12-14T13:00:00Z",  # future relative to fixed_now (12:00Z)
            "since=2026-12-14T10:00:00+05:30",  # unencoded '+' offset
            "since=not-a-timestamp",
            "until=2026-12-14",
            "severity=urgent",
            "severity=INFO",
            "severity=",
        ],
    )
    def test_export_rejects_invalid_params_with_400(
        self,
        client: TestClient,
        bad_query: str,
    ) -> None:
        resp = client.get(f"/handoffs/export?{bad_query}")
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] == "validation_error"
        assert isinstance(body["details"], list) and len(body["details"]) >= 1

    def test_export_empty_window_markdown_returns_200_structure(
        self,
        client: TestClient,
    ) -> None:
        resp = client.get("/handoffs/export")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "text/markdown; charset=utf-8"
        assert resp.text == (
            "# Shift Handoff Briefing\n\n"
            "**Period:** 2026-12-13T12:00:00.000000Z to 2026-12-14T12:00:00.000000Z\n"
            "**Total handoffs:** 0\n\n"
            "No handoffs recorded in this period.\n"
        )

    def test_export_empty_window_json_returns_200_structure(
        self,
        client: TestClient,
    ) -> None:
        resp = client.get("/handoffs/export?format=json")
        assert resp.status_code == 200
        assert resp.json() == {
            "title": "Shift Handoff Briefing",
            "period": {
                "since": "2026-12-13T12:00:00.000000Z",
                "until": "2026-12-14T12:00:00.000000Z",
            },
            "count": 0,
            "handoffs": [],
        }


