# Feature Specification — List and Filter Handoffs

## Status

approved

## Intent

Allow incoming teammates to query recent handoff entries newest-first via `GET /handoffs` with optional inclusive `since`/`until` UTC timestamp bounds, optional case-sensitive `severity` filtering, and a bounded `limit` so they can quickly inspect relevant warnings and unfinished work.

## Requirements

- `REQ-HANDOFF-LIST-1` — Query handoffs: Expose `GET /handoffs` returning `200 OK` with `{"items": [...], "count": <int>, "limit": <int>}` ordered newest-first (`ORDER BY timestamp DESC, seq DESC`); support optional `since` and `until` timezone-aware ISO-8601 timestamps (normalized to UTC, inclusive `since <= timestamp <= until`), optional case-sensitive `severity` (`info` | `warning` | `critical`), and optional integer `limit` (default `50`, range `1..200`); reject malformed, naive, date-only, or space-corrupted timestamps, inverted ranges (`since > until`), invalid/empty `severity`, and invalid/out-of-range `limit` values with HTTP `400 Bad Request` (`ErrorResponse` envelope).

## Acceptance criteria

- `AC-HANDOFF-LIST-1` — Default `GET /handoffs` returns recent entries ordered newest-first (`timestamp DESC, seq DESC`) up to the documented default `limit` of `50` (`200 OK` with `{"items": [], "count": 0, "limit": 50}` when empty); custom `limit` in `1..200` is respected, while `<= 0`, `> 200`, booleans, floats, or non-integers return HTTP `400 Bad Request`.
- `AC-HANDOFF-LIST-2` — Filtering by `?severity=<level>` returns only matching entries (with AND semantics when combined with `since`/`until`); invalid or empty `severity` values (`?severity=urgent`, `?severity=INFO`, `?severity=`) return HTTP `400 Bad Request`.
- `AC-HANDOFF-LIST-3` — Valid `since` and/or `until` parameters apply inclusive UTC bounds (`since <= timestamp <= until`, normalizing explicit offsets such as `%2B05:30`); malformed, naive, date-only, unencoded-plus space-corrupted timestamps, or inverted windows (`since > until`) return HTTP `400 Bad Request` with `ErrorResponse` without returning `500`.

## Out of scope

- Offset or cursor pagination (`offset`, `cursor`) and full-text substring search.
- Sorting directions other than newest-first on `GET /handoffs`.

## Open questions

None — inclusive time bounds, `limit` range (`1..200`, default `50`), and `400` error behavior resolved prior to approval.

## Amendments

- 2026-12-14: Initial specification authored and approved from `.cursor/specs/shift-hand-off-mvp-1/spec.md`.
