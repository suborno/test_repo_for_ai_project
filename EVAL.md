# Evaluation Tasks

Candidate task rows for the Shift Handoff Log repository. Each row is registered via `practice.register_task` before its first implementation commit.

## Declared values (human-declared, not computed)

- Declared overhead re-prompts: 0
- Declared fallback re-prompts: 0

Computed MCP re-prompt counts from the assessment run stay separate from the declared values above.

## Candidate tasks

| spec_path | ac_ids | size | clarity | task_id | arm | registration_result |
| --- | --- | --- | --- | --- | --- | --- |
| `specs/handoff-create.md` | `AC-HANDOFF-CREATE-1,AC-HANDOFF-CREATE-2,AC-HANDOFF-CREATE-3` | M | 2 | unobservable | unobservable | Assessment sync delayed (`client_request_id=handoff-task1-create`; server `uq_ide_event_event_tool_call` on retry) |
| `specs/handoff-list.md` | `AC-HANDOFF-LIST-1,AC-HANDOFF-LIST-2,AC-HANDOFF-LIST-3` | M | 2 | unobservable | unobservable | Assessment sync delayed (`client_request_id=handoff-task2-list`; server `uq_ide_event_event_tool_call` on retry) |
| `specs/handoff-export.md` | `AC-HANDOFF-EXPORT-1,AC-HANDOFF-EXPORT-2` | S | 3 | unobservable | unobservable | Assessment sync delayed (`client_request_id=handoff-task3-export`; server `uq_ide_event_event_tool_call` on retry) |
