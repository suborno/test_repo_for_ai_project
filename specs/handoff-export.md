# Feature Specification — Export Shift Briefing

## Status

approved

## Intent

Allow an incoming teammate to export a complete chronological shift briefing via `GET /handoffs/export` as Markdown (default) or JSON over a requested or default 24-hour time window so they can read or share a structured handoff summary before starting work.

## Requirements

- `REQ-HANDOFF-EXPORT-1` — Briefing export: Expose `GET /handoffs/export` supporting `?format=markdown` (default, `text/markdown; charset=utf-8`) and `?format=json` (`application/json`), inclusive `since`/`until` UTC ISO-8601 window bounds or mutually exclusive finite `hours` (`0 < hours <= 8760`, defaulting to the last 24 hours when no window parameter is supplied), and optional case-sensitive `severity` filtering; return all matching entries (no row cap) ordered chronologically oldest-first (`ORDER BY timestamp ASC, seq ASC`), indenting multiline summaries in Markdown so list structure remains intact, returning a valid empty briefing (`200 OK`) when zero entries match, and rejecting invalid `format`, `hours`, conflicting `hours` + `since`/`until`, `since > until` (including future `since` when `until` is omitted), invalid timestamps, or invalid `severity` with HTTP `400 Bad Request` (`ErrorResponse`).

## Acceptance criteria

- `AC-HANDOFF-EXPORT-1` — Exporting a valid time window returns HTTP `200 OK` with all matching handoffs (exceeding Task 2's 50-row list limit when applicable) in chronological order (`timestamp ASC, seq ASC`), rendering title, UTC period, total count, and per-entry severity, UTC timestamp, `author_id`, and multiline-safe summary in Markdown or `HandoffExportResponse` JSON; invalid `format`, `hours`, mutually exclusive `hours` + `since`/`until`, `since > until`, invalid timestamps, or invalid `severity` return HTTP `400 Bad Request`.
- `AC-HANDOFF-EXPORT-2` — Exporting an empty window returns HTTP `200 OK` with a valid empty briefing structure rather than an error (`# Shift Handoff Briefing`, `**Period:** ...`, `**Total handoffs:** 0`, and `No handoffs recorded in this period.` for Markdown; `count: 0` and `handoffs: []` for JSON).

## Out of scope

- Export formats other than `markdown` and `json` (such as CSV, PDF, or HTML).
- Push notifications, email/Slack delivery, or scheduled background exports.

## Open questions

None — export formats, chronological ordering, no row cap, and 24-hour default window resolved prior to approval.

## Amendments

- 2026-12-14: Initial specification authored and approved from `.cursor/specs/shift-hand-off-mvp-1/spec.md`.
