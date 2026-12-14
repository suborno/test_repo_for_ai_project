from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, cast

from shift_handoff.errors import DomainValidationError

SeverityLiteral = Literal["info", "warning", "critical"]
ExportFormatLiteral = Literal["markdown", "json"]

ALLOWED_SEVERITIES: frozenset[str] = frozenset({"info", "warning", "critical"})
ALLOWED_EXPORT_FORMATS: frozenset[str] = frozenset({"markdown", "json"})
_STRICT_INT_RE = re.compile(r"^-?[0-9]+$")


def format_utc_timestamp(dt: datetime) -> str:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise DomainValidationError(
            [{"field": "timestamp", "reason": "Datetime must be timezone-aware"}]
        )
    utc_dt = dt.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc_timestamp(raw: str, field_name: str = "timestamp") -> datetime:
    if not isinstance(raw, str) or not raw:
        raise DomainValidationError(
            [{"field": field_name, "reason": "Timestamp must be a non-empty ISO-8601 string"}]
        )
    if any(ch.isspace() for ch in raw):
        raise DomainValidationError(
            [
                {
                    "field": field_name,
                    "reason": "Timestamp must be a valid ISO-8601 string without whitespace",
                }
            ]
        )
    if "T" not in raw and "t" not in raw:
        raise DomainValidationError(
            [
                {
                    "field": field_name,
                    "reason": "Date-only strings are not allowed; provide full ISO-8601 timestamp with timezone",
                }
            ]
        )
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise DomainValidationError(
            [{"field": field_name, "reason": "Invalid ISO-8601 timestamp format"}]
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DomainValidationError(
            [
                {
                    "field": field_name,
                    "reason": "Naive timestamps are not allowed; include 'Z' or an explicit UTC offset",
                }
            ]
        )
    return parsed.astimezone(timezone.utc)


def parse_optional_severity(
    raw: str | None, field_name: str = "severity"
) -> SeverityLiteral | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or raw not in ALLOWED_SEVERITIES:
        raise DomainValidationError(
            [
                {
                    "field": field_name,
                    "reason": "severity must be one of: 'info', 'warning', 'critical'",
                }
            ]
        )
    return cast(SeverityLiteral, raw)


def parse_limit(
    raw: str | int | None,
    *,
    default: int = 50,
    min_val: int = 1,
    max_val: int = 200,
) -> int:
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise DomainValidationError(
            [
                {
                    "field": "limit",
                    "reason": f"limit must be an integer between {min_val} and {max_val}",
                }
            ]
        )
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, str):
        if not _STRICT_INT_RE.match(raw):
            raise DomainValidationError(
                [
                    {
                        "field": "limit",
                        "reason": f"limit must be an integer between {min_val} and {max_val}",
                    }
                ]
            )
        value = int(raw)
    else:
        raise DomainValidationError(
            [
                {
                    "field": "limit",
                    "reason": f"limit must be an integer between {min_val} and {max_val}",
                }
            ]
        )

    if value < min_val or value > max_val:
        raise DomainValidationError(
            [{"field": "limit", "reason": f"limit must be between {min_val} and {max_val}"}]
        )
    return value


def parse_export_format(raw: str | None) -> ExportFormatLiteral:
    if raw is None:
        return "markdown"
    if not isinstance(raw, str) or raw not in ALLOWED_EXPORT_FORMATS:
        raise DomainValidationError(
            [
                {
                    "field": "format",
                    "reason": "format must be one of: 'markdown', 'json'",
                }
            ]
        )
    return cast(ExportFormatLiteral, raw)


def parse_positive_hours(raw: str | float | int, *, max_hours: float = 8760.0) -> float:
    if isinstance(raw, bool):
        raise DomainValidationError(
            [{"field": "hours", "reason": f"hours must be a finite number in (0, {max_hours:g}]"}]
        )
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        if not raw or any(ch.isspace() for ch in raw) or "_" in raw:
            raise DomainValidationError(
                [
                    {
                        "field": "hours",
                        "reason": f"hours must be a finite number in (0, {max_hours:g}]",
                    }
                ]
            )
        try:
            value = float(raw)
        except ValueError as exc:
            raise DomainValidationError(
                [
                    {
                        "field": "hours",
                        "reason": f"hours must be a finite number in (0, {max_hours:g}]",
                    }
                ]
            ) from exc
    else:
        raise DomainValidationError(
            [{"field": "hours", "reason": f"hours must be a finite number in (0, {max_hours:g}]"}]
        )

    if not math.isfinite(value) or value <= 0.0 or value > max_hours:
        raise DomainValidationError(
            [{"field": "hours", "reason": f"hours must be a finite number in (0, {max_hours:g}]"}]
        )
    return value


def resolve_export_window(
    *,
    since: str | None,
    until: str | None,
    hours: str | None,
    now_utc: datetime,
) -> tuple[datetime, datetime]:
    resolved_now = now_utc.astimezone(timezone.utc)

    if hours is not None:
        if since is not None or until is not None:
            raise DomainValidationError(
                [
                    {
                        "field": "hours",
                        "reason": "hours cannot be combined with since or until",
                    }
                ]
            )
        parsed_hours = parse_positive_hours(hours)
        return (resolved_now - timedelta(hours=parsed_hours), resolved_now)

    if since is None and until is None:
        return (resolved_now - timedelta(hours=24), resolved_now)

    if since is not None and until is not None:
        since_dt = parse_utc_timestamp(since, "since")
        until_dt = parse_utc_timestamp(until, "until")
        if since_dt > until_dt:
            raise DomainValidationError(
                [{"field": "since", "reason": "since must be less than or equal to until"}]
            )
        return (since_dt, until_dt)

    if since is not None:
        since_dt = parse_utc_timestamp(since, "since")
        if since_dt > resolved_now:
            raise DomainValidationError(
                [
                    {
                        "field": "since",
                        "reason": "since must not be in the future when until is omitted",
                    }
                ]
            )
        return (since_dt, resolved_now)

    assert until is not None
    until_dt = parse_utc_timestamp(until, "until")
    return (until_dt - timedelta(hours=24), until_dt)
