from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from shift_handoff.errors import DomainValidationError
from shift_handoff.validators import (
    format_utc_timestamp,
    parse_export_format,
    parse_limit,
    parse_optional_severity,
    parse_utc_timestamp,
    resolve_export_window,
)


@pytest.mark.parametrize(
    ("raw", "expected_formatted"),
    [
        ("2026-12-14T10:30:00Z", "2026-12-14T10:30:00.000000Z"),
        ("2026-12-14T10:30:00.123456Z", "2026-12-14T10:30:00.123456Z"),
        ("2026-12-14T16:00:00+05:30", "2026-12-14T10:30:00.000000Z"),
        ("2026-12-14T06:30:00-04:00", "2026-12-14T10:30:00.000000Z"),
        ("2026-12-14t10:30:00+00:00", "2026-12-14T10:30:00.000000Z"),
    ],
)
def test_parse_utc_timestamp_normalizes_offsets(raw: str, expected_formatted: str) -> None:
    dt = parse_utc_timestamp(raw, "timestamp")
    assert dt.tzinfo == timezone.utc
    formatted = format_utc_timestamp(dt)
    assert formatted == expected_formatted
    assert len(formatted) == 27


@pytest.mark.parametrize(
    "invalid_raw",
    [
        "",
        "   ",
        "not-a-date",
        "2026-12-14",
        "2026-12-14T10:30:00",
        "2026-12-14 10:30:00Z",
        "2026-12-14T10:00:00 05:30",
        "2026-13-40T10:00:00Z",
    ],
)
def test_parse_utc_timestamp_rejects_naive_date_only_and_space_corrupted_offset(
    invalid_raw: str,
) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        parse_utc_timestamp(invalid_raw, "since")

    err = exc_info.value
    assert isinstance(err, ValueError)
    assert err.details[0]["field"] == "since"


def test_format_utc_timestamp_rejects_naive_datetime() -> None:
    naive = datetime(2026, 12, 14, 10, 30, 0)
    with pytest.raises(DomainValidationError):
        format_utc_timestamp(naive)


def test_parse_limit_and_severity_strict_validation() -> None:
    assert parse_limit(None) == 50
    assert parse_limit("1") == 1
    assert parse_limit("200") == 200
    assert parse_limit(10) == 10

    for bad_limit in (True, False, 0, -1, 201, "", " ", "10.0", "1_0", "abc", "true"):
        with pytest.raises(DomainValidationError) as limit_exc:
            parse_limit(bad_limit)  # type: ignore[arg-type]
        assert limit_exc.value.details[0]["field"] == "limit"

    assert parse_optional_severity(None) is None
    for valid_sev in ("info", "warning", "critical"):
        assert parse_optional_severity(valid_sev) == valid_sev

    bad_severities: list[Any] = ["", " ", "INFO", "Warning", "urgent", 1]
    for bad_sev in bad_severities:
        with pytest.raises(DomainValidationError) as sev_exc:
            parse_optional_severity(bad_sev)
        assert sev_exc.value.details[0]["field"] == "severity"


def test_resolve_export_window_default_and_variants(fixed_now: datetime) -> None:
    # Default 24 hours
    since_dt, until_dt = resolve_export_window(
        since=None, until=None, hours=None, now_utc=fixed_now
    )
    assert format_utc_timestamp(since_dt) == "2026-12-13T12:00:00.000000Z"
    assert format_utc_timestamp(until_dt) == "2026-12-14T12:00:00.000000Z"

    # Explicit hours
    since_h, until_h = resolve_export_window(
        since=None, until=None, hours="6", now_utc=fixed_now
    )
    assert format_utc_timestamp(since_h) == "2026-12-14T06:00:00.000000Z"
    assert format_utc_timestamp(until_h) == "2026-12-14T12:00:00.000000Z"

    # Explicit since + until
    since_both, until_both = resolve_export_window(
        since="2026-12-14T01:00:00Z",
        until="2026-12-14T05:00:00Z",
        hours=None,
        now_utc=fixed_now,
    )
    assert format_utc_timestamp(since_both) == "2026-12-14T01:00:00.000000Z"
    assert format_utc_timestamp(until_both) == "2026-12-14T05:00:00.000000Z"

    # Only since
    since_only, until_now = resolve_export_window(
        since="2026-12-14T08:00:00Z",
        until=None,
        hours=None,
        now_utc=fixed_now,
    )
    assert format_utc_timestamp(since_only) == "2026-12-14T08:00:00.000000Z"
    assert format_utc_timestamp(until_now) == "2026-12-14T12:00:00.000000Z"

    # Only until
    since_24_before, until_only = resolve_export_window(
        since=None,
        until="2026-12-14T08:00:00Z",
        hours=None,
        now_utc=fixed_now,
    )
    assert format_utc_timestamp(since_24_before) == "2026-12-13T08:00:00.000000Z"
    assert format_utc_timestamp(until_only) == "2026-12-14T08:00:00.000000Z"

    # Export format helper
    assert parse_export_format(None) == "markdown"
    assert parse_export_format("markdown") == "markdown"
    assert parse_export_format("json") == "json"


def test_resolve_export_window_rejects_conflicts_future_since_and_invalid_hours(
    fixed_now: datetime,
) -> None:
    # Conflicts: hours with since or until
    for kwargs in (
        {"since": "2026-12-14T08:00:00Z", "until": None, "hours": "24"},
        {"since": None, "until": "2026-12-14T10:00:00Z", "hours": "24"},
    ):
        with pytest.raises(DomainValidationError) as conflict_exc:
            resolve_export_window(**kwargs, now_utc=fixed_now)
        assert conflict_exc.value.details[0]["field"] == "hours"

    # Inverted since > until and future since when until is omitted
    for since_val, until_val in (
        ("2026-12-14T10:00:00Z", "2026-12-14T09:00:00Z"),
        ("2026-12-14T12:00:01Z", None),
    ):
        with pytest.raises(DomainValidationError) as inv_exc:
            resolve_export_window(
                since=since_val, until=until_val, hours=None, now_utc=fixed_now
            )
        assert inv_exc.value.details[0]["field"] == "since"

    # Invalid hours values
    for bad_hours in ("0", "-5", "NaN", "inf", "-inf", "8761", "abc", "", " 24 ", "1_0"):
        with pytest.raises(DomainValidationError) as hours_exc:
            resolve_export_window(
                since=None, until=None, hours=bad_hours, now_utc=fixed_now
            )
        assert hours_exc.value.details[0]["field"] == "hours"

    # Invalid export formats
    for bad_fmt in ("csv", "MARKDOWN", "JSON", ""):
        with pytest.raises(DomainValidationError) as fmt_exc:
            parse_export_format(bad_fmt)
        assert fmt_exc.value.details[0]["field"] == "format"
