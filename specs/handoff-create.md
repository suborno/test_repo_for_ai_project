# Feature Specification — Create Handoff Entry

## Status

approved

## Intent

Allow a teammate ending a shift or focus block to record an end-of-shift handoff note via `POST /handoffs` with an author identifier, UTC timestamp, severity level, and bounded summary so incoming teammates have durable operational context across restarts, plus `GET /health` to verify local storage readiness.

## Requirements

- `REQ-HANDOFF-CREATE-1` — Store handoff record: Persist each valid `POST /handoffs` submission atomically in local SQLite storage (`HANDOFF_DB_PATH`, WAL mode) with a server-generated UUIDv4 `id`, trimmed `author_id` (`1..100` chars), canonical UTC ISO-8601 `timestamp` (`YYYY-MM-DDTHH:MM:SS.ffffffZ`, defaulting to current server UTC time when omitted and normalizing explicit timezone offsets to UTC), `severity` (`info` | `warning` | `critical`), and trimmed `summary` (`1..1000` chars), returning HTTP `201 Created` with the persisted `HandoffRecord` JSON; expose `GET /health` returning `200 {"status": "ok"}` when SQLite is reachable and `503` when storage is unavailable.
- `REQ-HANDOFF-CREATE-2` — Validate input: Enforce strict JSON types (`extra="forbid"`, `StrictStr`), non-empty trimmed `author_id` (`1..100` chars) and `summary` (`1..1000` chars), case-sensitive `severity` (`info` | `warning` | `critical`), and timezone-aware ISO-8601 `timestamp` when supplied (rejecting naive or date-only strings); reject malformed JSON, missing fields, invalid types, unknown keys, or out-of-range values with HTTP `400 Bad Request` (`ErrorResponse` envelope `{"error", "message", "details"}`) without persisting partial rows.

## Acceptance criteria

- `AC-HANDOFF-CREATE-1` — Valid payload is stored in SQLite and returns HTTP `201 Created` with a stable UUIDv4 `id`, trimmed `author_id` (up to 100 chars), canonical UTC `timestamp` ending in `Z` (server UTC default when omitted; non-UTC offsets normalized to UTC), `severity`, and `summary` (up to 1000 chars); duplicate submissions create distinct records, and stored entries survive application restart.
- `AC-HANDOFF-CREATE-2` — Missing required fields (`author_id`, `severity`, `summary`), empty/whitespace-only strings, over-length fields (`author_id > 100` or `summary > 1000`), non-string JSON types, naive/date-only/malformed timestamps, unknown extra fields, and invalid JSON bodies return HTTP `400 Bad Request` with `{"error", "message", "details"}` without storing partial rows.
- `AC-HANDOFF-CREATE-3` — `severity` must be an exact case-sensitive match for `"info"`, `"warning"`, or `"critical"`; invalid values (such as `"urgent"`, `"INFO"`, `"Warning"`, `""`, `null`, or integers) are rejected with HTTP `400 Bad Request` referencing `severity` and leave stored row count unchanged.

## Out of scope

- Updating, deleting, or fetching a single handoff by ID (`PUT`, `PATCH`, `DELETE`, `GET /handoffs/{id}`).
- Deduplication or client-supplied idempotency keys on `POST /handoffs`.
- Authentication, authorization, user accounts, or multi-tenant isolation.

## Open questions

None — all input validation, timestamp, and HTTP status decisions resolved prior to approval.

## Amendments

- 2026-12-14: Initial specification authored and approved from `.cursor/specs/shift-hand-off-mvp-1/spec.md`.
