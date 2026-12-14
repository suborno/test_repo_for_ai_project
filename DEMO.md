# Demo Plan — Shift Handoff Log

## Purpose

Walk through the local Shift Handoff Log HTTP service (`POST /handoffs`, `GET /handoffs`, `GET /handoffs/export`, and `GET /health`) showing durable handoff creation, strict `400` input validation, severity and UTC time-window filtering, and chronological Markdown/JSON shift briefing export.

## Approved acceptance criteria to demonstrate

- `AC-HANDOFF-CREATE-1` — Create and persist a valid handoff entry returning `201` with a stable UUIDv4 `id` (`specs/handoff-create.md`)
- `AC-HANDOFF-CREATE-2` — Reject missing or invalid fields with `400` without storing partial rows (`specs/handoff-create.md`)
- `AC-HANDOFF-CREATE-3` — Reject non-enumerated `severity` values with `400` (`specs/handoff-create.md`)
- `AC-HANDOFF-LIST-1` — List recent handoffs newest-first up to the bounded limit (`specs/handoff-list.md`)
- `AC-HANDOFF-LIST-2` — Filter handoffs by `severity` (`specs/handoff-list.md`)
- `AC-HANDOFF-LIST-3` — Filter by inclusive UTC time bounds and return `400` on invalid time ranges (`specs/handoff-list.md`)
- `AC-HANDOFF-EXPORT-1` — Export chronological Markdown and JSON shift briefings for a requested or 24-hour window (`specs/handoff-export.md`)
- `AC-HANDOFF-EXPORT-2` — Return a valid empty briefing structure (`200`) for an empty time window (`specs/handoff-export.md`)

## Demo notes

1. Start the service using the command in `DEPLOY.md` (`HANDOFF_DB_PATH=./demo-handoffs.db .venv/bin/uvicorn shift_handoff.main:app --host 127.0.0.1 --port 8000`) and query `GET /health`.
2. Submit a valid `warning` and `critical` handoff via `POST /handoffs`, plus one invalid payload (missing field / invalid severity) to show `400` validation behavior.
3. Query `GET /handoffs` (default list) and `GET /handoffs?severity=warning` plus an invalid `?since=` parameter.
4. Export the last-24-hour briefing via `GET /handoffs/export` (Markdown) and `GET /handoffs/export?format=json`, plus a historical empty window (`?since=2020-01-01T00:00:00Z&until=2020-01-02T00:00:00Z`).
