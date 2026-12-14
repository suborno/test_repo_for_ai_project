# Deploy — Shift Handoff Log (Local Execution)

## Deployment target

Single-process local HTTP server bound to `127.0.0.1:8000` (`localhost`) backed by a local SQLite database file (`HANDOFF_DB_PATH`, defaulting to `./handoffs.db` with WAL journaling enabled). No external credentials or secrets are required.

## Workflow

1. Install runtime and development dependencies into `.venv`:
   ```bash
   uv pip install --python .venv/bin/python -e ".[dev]"
   ```
2. Start the FastAPI HTTP service locally:
   ```bash
   HANDOFF_DB_PATH=./handoffs.db .venv/bin/uvicorn shift_handoff.main:app --host 127.0.0.1 --port 8000
   ```

## Verification

Immediate checks documented as examples only:

- Health check example:
  ```bash
  curl -sS http://127.0.0.1:8000/health
  ```
- Smoke check example (create, list, and export):
  ```bash
  curl -sS -X POST http://127.0.0.1:8000/handoffs \
    -H "Content-Type: application/json" \
    -d '{"author_id":"alice","severity":"warning","summary":"Monitor Redis memory after cache warm-up."}'
  curl -sS "http://127.0.0.1:8000/handoffs?severity=warning"
  curl -sS "http://127.0.0.1:8000/handoffs/export?hours=24"
  ```
- Automated test suite command:
  ```bash
  .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest -q
  ```

## Rollback

Stop the running `uvicorn` process (`SIGINT` / `Ctrl+C`), check out the prior known-good commit, and restart `uvicorn`. If a local SQLite file needs to be reset during local testing, point `HANDOFF_DB_PATH` to a fresh file path or restore a backup copy of `./handoffs.db` (plus `-wal`/`-shm` sidecars when stopped).

## Linked acceptance criteria

- `AC-HANDOFF-CREATE-1` — Valid handoff payload persisted in SQLite with stable UUIDv4 ID (`specs/handoff-create.md`)
- `AC-HANDOFF-CREATE-2` — Missing or invalid fields rejected with `400` without partial rows (`specs/handoff-create.md`)
- `AC-HANDOFF-CREATE-3` — Invalid severity rejected with `400` (`specs/handoff-create.md`)
- `AC-HANDOFF-LIST-1` — Default recent list newest-first up to bounded limit (`specs/handoff-list.md`)
- `AC-HANDOFF-LIST-2` — Severity filter returns matching entries (`specs/handoff-list.md`)
- `AC-HANDOFF-LIST-3` — Invalid time parameters rejected with `400` without `500` (`specs/handoff-list.md`)
- `AC-HANDOFF-EXPORT-1` — Chronological Markdown and JSON shift briefing export (`specs/handoff-export.md`)
- `AC-HANDOFF-EXPORT-2` — Empty window returns valid empty briefing structure (`specs/handoff-export.md`)
