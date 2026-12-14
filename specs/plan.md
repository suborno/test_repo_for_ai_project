# Shift Handoff Log — Implementation Plan

## Summary

Deliver a local-first Shift Handoff Log HTTP service so teammates ending a focus block or shift can record durable handoff entries, and incoming teammates can list, filter, and export chronological shift briefings across restarts.

```text
Client -> API -> Storage
```

## Plan items

- Persist validated handoff records with a stable server-generated identifier, trimmed author identifier, normalized UTC timestamp, severity enum (`info`, `warning`, `critical`), and bounded summary text (`REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`).
- Verify handoff creation behavior across valid payloads, missing/invalid fields without partial persistence, severity validation, and restart durability (`REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3`).
- Query stored handoff records newest-first up to a bounded limit with optional inclusive `since`/`until` UTC timestamp filters and optional severity filtering (`REQ-HANDOFF-LIST-1`).
- Verify default list ordering/limits, severity filtering, inclusive time window bounds, and client error responses on invalid time/filter parameters (`REQ-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-2`, `AC-HANDOFF-LIST-3`).
- Export chronological shift briefings in Markdown and JSON formats over a requested or default 24-hour time window, including graceful empty-window output (`REQ-HANDOFF-EXPORT-1`).
- Verify window export completeness/ordering and empty-window briefing structures without error (`REQ-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-2`).

## Traceability

- `specs/handoff-create.md`: `REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2` -> `AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3`
- `specs/handoff-list.md`: `REQ-HANDOFF-LIST-1` -> `AC-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-2`, `AC-HANDOFF-LIST-3`
- `specs/handoff-export.md`: `REQ-HANDOFF-EXPORT-1` -> `AC-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-2`
