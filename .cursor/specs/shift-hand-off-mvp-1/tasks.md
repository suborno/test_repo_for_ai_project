# Shift Handoff Log (MVP 1) — Implementation Tasks

- **Source Spec:** `.cursor/specs/shift-hand-off-mvp-1/spec.md`
- **Source Plan:** `.cursor/specs/shift-hand-off-mvp-1/plan.md`
- **Verification Convention:** Run every `pytest` command via the starter-kit test wrapper (`.venv/bin/python3 capture/hk-capture.py test -- <pytest-command>`) or directly with `.venv/bin/pytest`.

---

## Phase 1 — SDD Governance & Task 1 (`POST /handoffs` + `GET /health`)

- [x] **Task 1: Promote Task 1 spec, update `EVAL.md`, activate hooks, and register Task 1**
  - **Target files:** `specs/plan.md`, `specs/handoff-create.md`, `EVAL.md`
  - **Implementation details:**
    - Replace `FILL:` placeholders in `specs/plan.md` linking plan items to `REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`, `REQ-HANDOFF-LIST-1`, `REQ-HANDOFF-EXPORT-1`.
    - Create `specs/handoff-create.md` (`Status: approved` after review) with `REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`, and `AC-HANDOFF-CREATE-1..3` from `.cursor/specs/shift-hand-off-mvp-1/spec.md`.
    - Add Task 1 candidate row to `EVAL.md` (`specs/handoff-create.md`, `AC-HANDOFF-CREATE-1,AC-HANDOFF-CREATE-2,AC-HANDOFF-CREATE-3`, size `M`, clarity `2`).
    - Activate `.githooks` (`git config core.hooksPath .githooks` and `chmod +x .githooks/post-commit .githooks/prepare-commit-msg`) and invoke `practice.register_task` (`client_request_id="handoff-task1-create"`) before the first implementation commit.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py status
    ```

- [x] **Task 2: Scaffold `pyproject.toml`, install dependencies into `.venv`, and create base test fixtures**
  - **Target files:** `pyproject.toml`, `src/shift_handoff/__init__.py`, `tests/conftest.py`
  - **Implementation details:**
    - Create `pyproject.toml` with `src/` layout, runtime dependencies (`fastapi>=0.115,<1.0`, `uvicorn>=0.32,<1.0`, `pydantic>=2.9,<3.0`), dev optional dependencies (`pytest>=8.3,<9.0`, `httpx>=0.27,<1.0`), and `[tool.pytest.ini_options]` (`pythonpath = ["src"]`, `testpaths = ["tests"]`).
    - Install editable package + dev deps using `uv pip install --python .venv/bin/python -e ".[dev]"`.
    - Create `src/shift_handoff/__init__.py` (package marker) and `tests/conftest.py` with initial `tmp_db_path`, `fixed_now`, and `count_rows` fixtures.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest --collect-only -q
    ```

- [x] **Task 3: Implement environment configuration (`config.py`)**
  - **Target files:** `src/shift_handoff/config.py`, `tests/shift_handoff/test_config.py`
  - **Implementation details:**
    - Define frozen dataclass `Settings(db_path: Path, sqlite_busy_timeout_ms: int = 5000)`.
    - Implement `load_settings() -> Settings` reading `HANDOFF_DB_PATH` from `os.environ` (default `./handoffs.db`).
    - Add unit tests in `tests/shift_handoff/test_config.py` covering default path, `HANDOFF_DB_PATH` override via `monkeypatch`, and default busy timeout.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_config.py -q
    ```

- [x] **Task 4: Implement domain exceptions, error handlers, and UTC timestamp validators (`errors.py`, `validators.py`)**
  - **Target files:** `src/shift_handoff/errors.py`, `src/shift_handoff/validators.py`, `tests/shift_handoff/test_validators.py`
  - **Implementation details:**
    - In `errors.py`: implement `DomainValidationError(ValueError)` (carrying `details` and `message`), `StorageError(RuntimeError)`, and `register_exception_handlers(app)` mapping `RequestValidationError` -> `400` (`invalid_json` vs `validation_error`), `DomainValidationError` -> `400`, `StorageError` -> `503` (`storage_unavailable`), `StarletteHTTPException` -> `404`/`405`, and fallback `Exception` -> `500` (`internal_error`) without leaking tracebacks.
    - In `validators.py`: define `ALLOWED_SEVERITIES`, `format_utc_timestamp(dt) -> str` (fixed-width 27-char `YYYY-MM-DDTHH:MM:SS.ffffffZ`), and `parse_utc_timestamp(raw, field_name) -> datetime` (rejecting date-only, naive, and malformed ISO-8601 strings; converting non-UTC offsets to UTC).
    - In `tests/shift_handoff/test_validators.py`: test UTC offset normalization (`+05:30`, `-04:00`, `Z`) and rejection of naive/date-only/malformed/space-corrupted (`"2026-12-14T10:00:00 05:30"`) inputs raising `DomainValidationError` (instance of `ValueError`).
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_validators.py -q
    ```

- [x] **Task 5: Implement Task 1 & shared Pydantic v2 schemas (`schemas.py`)**
  - **Target files:** `src/shift_handoff/schemas.py`, `tests/shift_handoff/test_schemas.py`
  - **Implementation details:**
    - Define `Severity`, `ErrorDetail`, `ErrorResponse`, `HealthResponse`, `HandoffCreateRequest` (`ConfigDict(extra="forbid")`, `StrictStr` for `author_id`/`summary`/`timestamp`, trimmed `author_id` 1..100, trimmed non-whitespace `summary` 1..1000, UTC timestamp normalization delegating to `validators.py`), and `HandoffRecord`.
    - Add unit tests in `tests/shift_handoff/test_schemas.py` verifying boundary lengths (`100` / `1000`), rejection of `101` / `1001`, whitespace-only values, non-string types (`123`, `True`), extra fields, invalid case-sensitive severities, and naive timestamps.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_schemas.py -q
    ```

- [x] **Task 6: Implement SQLite repository core (`repository.py`)**
  - **Target files:** `src/shift_handoff/repository.py`, `tests/shift_handoff/test_repository.py`, `tests/conftest.py`
  - **Implementation details:**
    - Implement `HandoffRepository(db_path: Path, busy_timeout_ms: int = 5000)` with centralized `@contextmanager _connect()` configuring `sqlite3.Row`, `PRAGMA busy_timeout`, `PRAGMA synchronous=NORMAL`, commit/rollback, close, and `sqlite3.Error` -> `StorageError` wrapping.
    - Implement `initialize()` (create parent dir, set `PRAGMA journal_mode=WAL;` once, create `handoffs` table with `seq INTEGER PRIMARY KEY AUTOINCREMENT` and both indexes), `check_health()` (`SELECT 1`), and atomic `insert(record)`.
    - Add `settings` and `repository` fixtures in `tests/conftest.py` and tests in `tests/shift_handoff/test_repository.py` covering WAL init, insert persistence, duplicate payloads with distinct IDs, and `sqlite3.OperationalError` rollback/wrapping as `StorageError`.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_repository.py -q
    ```

- [x] **Task 7: Implement Task 1 service, routes, app factory, and end-to-end tests (`AC-HANDOFF-CREATE-1..3`, `GET /health`)**
  - **Target files:** `src/shift_handoff/service.py`, `src/shift_handoff/routes.py`, `src/shift_handoff/main.py`, `src/shift_handoff/__init__.py`, `tests/conftest.py`, `tests/shift_handoff/test_service.py`, `tests/shift_handoff/test_errors.py`, `tests/shift_handoff/test_main.py`, `tests/shift_handoff/test_routes.py`
  - **Implementation details:**
    - In `service.py`: implement `HandoffService(repository, clock=None)` and `create_handoff(payload)` generating UUIDv4 `id` and defaulting omitted `timestamp` to UTC clock.
    - In `routes.py`: implement `build_router(service, repository)` exposing `GET /health` (`200 {"status": "ok"}`) and `POST /handoffs` (`201 HandoffRecord`).
    - In `main.py`: implement `create_app(settings=None, clock=None) -> FastAPI` with lifespan calling `repository.initialize()`, registering exception handlers and router, and exporting module-level `app`; re-export `create_app` from `__init__.py`.
    - Add `service`, `app`, `client`, and `make_handoff` fixtures in `tests/conftest.py`.
    - Add tests in `test_service.py` (clock injection, distinct UUIDv4s), `test_errors.py` (`400` validation/invalid JSON, `404`/`405`, `503` without traceback, unhandled `Exception` -> `500 internal_error` without traceback), `test_main.py` (lifespan DB init + restart durability across two `create_app` instances), and `test_routes.py` (`TestHealthRoute`, `TestCreateHandoffRoute` covering all `AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3` assertions including multiline/Unicode/Markdown chars and zero partial rows via `count_rows`).
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_service.py tests/shift_handoff/test_errors.py tests/shift_handoff/test_main.py tests/shift_handoff/test_routes.py -q
    ```

---

## Phase 2 — Task 2 (`GET /handoffs` List & Filter)

- [x] **Task 8: Promote & register Task 2 spec, then add list validators, schema, and repository query**
  - **Target files:** `specs/handoff-list.md`, `EVAL.md`, `src/shift_handoff/validators.py`, `src/shift_handoff/schemas.py`, `src/shift_handoff/repository.py`, `tests/shift_handoff/test_validators.py`, `tests/shift_handoff/test_repository.py`
  - **Implementation details:**
    - Create approved `specs/handoff-list.md` (`REQ-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-1..3`), add Task 2 row to `EVAL.md`, and invoke `practice.register_task` (`client_request_id="handoff-task2-list"`) before coding.
    - In `validators.py`: implement `parse_optional_severity(raw)` (rejecting `""` and non-enum values) and `parse_limit(raw, default=50, min_val=1, max_val=200)` (rejecting booleans, floats, non-ints, `< 1`, `> 200`).
    - In `schemas.py`: add `HandoffListResponse(items, count, limit)`.
    - In `repository.py`: implement parameterized `list_handoffs(*, since=None, until=None, severity=None, limit=None, ascending=False)` with inclusive `timestamp >= ?` / `timestamp <= ?`, `severity = ?`, deterministic `ORDER BY timestamp DESC, seq DESC` (or `ASC, seq ASC`), and optional `LIMIT ?`.
    - Add unit tests in `test_validators.py` and `test_repository.py` for strict limit/severity parsing, inclusive bounds, and `seq` tie-breaking.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_validators.py tests/shift_handoff/test_repository.py -q
    ```

- [x] **Task 9: Implement Task 2 list service & `GET /handoffs` route (`AC-HANDOFF-LIST-1..3`)**
  - **Target files:** `src/shift_handoff/service.py`, `src/shift_handoff/routes.py`, `tests/shift_handoff/test_service.py`, `tests/shift_handoff/test_routes.py`, `tests/shift_handoff/test_errors.py`
  - **Implementation details:**
    - In `service.py`: implement `list_handoffs(*, since=None, until=None, severity=None, limit=None) -> HandoffListResponse`, validating `since`/`until` UTC timestamps, enforcing `since <= until`, validating `severity` and `limit`, and querying `repository.list_handoffs(ascending=False)`.
    - In `routes.py`: add `GET /handoffs` accepting `since`, `until`, `severity`, `limit` as `str | None = Query(default=None)` so all malformed query params return uniform `400 Bad Request`.
    - In `tests/shift_handoff/test_routes.py`: add `TestListHandoffsRoute` verifying empty DB envelope, default limit 50 + newest-first + `seq` tie-breaker (`AC-HANDOFF-LIST-1`), severity filter + combined AND filters + invalid severity `400` (`AC-HANDOFF-LIST-2`), inclusive boundaries (`timestamp == since`, `timestamp == until`, `since == until`), `%2B05:30` offset normalization, unencoded `+` offset rejection (`?since=2026-12-14T10:00:00+05:30`), and invalid/inverted time params returning `400` without `500` (`AC-HANDOFF-LIST-3`). Add `503` storage-error test for `GET /handoffs` in `test_errors.py`.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_service.py tests/shift_handoff/test_routes.py tests/shift_handoff/test_errors.py -q
    ```

---

## Phase 3 — Task 3 (`GET /handoffs/export` Shift Briefing) & Finalization

- [x] **Task 10: Promote & register Task 3 spec, then implement window validators, export schemas, and formatter**
  - **Target files:** `specs/handoff-export.md`, `EVAL.md`, `src/shift_handoff/validators.py`, `src/shift_handoff/schemas.py`, `src/shift_handoff/export_formatter.py`, `tests/shift_handoff/test_validators.py`, `tests/shift_handoff/test_export_formatter.py`
  - **Implementation details:**
    - Create approved `specs/handoff-export.md` (`REQ-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-1..2`), add Task 3 row to `EVAL.md`, and invoke `practice.register_task` (`client_request_id="handoff-task3-export"`) before coding.
    - In `validators.py`: add `ALLOWED_EXPORT_FORMATS`, `parse_export_format(raw)` (default `"markdown"`), `parse_positive_hours(raw, max_hours=8760.0)` (finite, `0 < h <= 8760`), and `resolve_export_window(*, since, until, hours, now_utc)` enforcing mutual exclusion (`hours` vs `since`/`until`), 24h default, single-bound defaults, and `since <= until`.
    - In `schemas.py`: add `ExportFormat`, `ExportPeriod(since, until)`, and `HandoffExportResponse(title, period, count, handoffs)`.
    - In `export_formatter.py`: implement `format_markdown_briefing(...)` (header, period, total count, two-space-indented multiline bullets, empty-window message `No handoffs recorded in this period.`) and `format_json_briefing(...)`.
    - Add unit tests in `test_validators.py` and `test_export_formatter.py`.
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest tests/shift_handoff/test_validators.py tests/shift_handoff/test_export_formatter.py -q
    ```

- [x] **Task 11: Implement Task 3 export service & `GET /handoffs/export` route (`AC-HANDOFF-EXPORT-1..2`), update docs, and run full test suite**
  - **Target files:** `src/shift_handoff/service.py`, `src/shift_handoff/routes.py`, `tests/shift_handoff/test_service.py`, `tests/shift_handoff/test_routes.py`, `tests/shift_handoff/test_errors.py`, `DEPLOY.md`, `DEMO.md`
  - **Implementation details:**
    - In `service.py`: implement `export_briefing(*, export_format=None, since=None, until=None, hours=None, severity=None)` querying `repository.list_handoffs(limit=None, ascending=True)` and returning formatted Markdown string or `HandoffExportResponse`.
    - In `routes.py`: add `GET /handoffs/export` returning `PlainTextResponse(..., media_type="text/markdown; charset=utf-8")` for `markdown` and `HandoffExportResponse` (`application/json`) for `json`.
    - In `tests/shift_handoff/test_routes.py`: add `TestExportHandoffsRoute` verifying default 24h chronological Markdown + `seq` tie-breaker, >50 rows with no cap (e.g., 60), `hours=6`, explicit `since`/`until` inclusive bounds, `since`-only, `until`-only, `%2B05:30`, `&severity=`, `?format=json` (preserving raw `\n`), multiline summary indentation, invalid param `400` responses including future `since`, `hours`=`NaN`/`inf`/`8761`/`abc`, `hours`+`until`, and unencoded `+` offset (`AC-HANDOFF-EXPORT-1`), plus empty-window `200` Markdown + JSON structures (`AC-HANDOFF-EXPORT-2`). Add `503` storage-error test for `GET /handoffs/export` in `test_errors.py`.
    - Fill `DEPLOY.md` (local `uvicorn` run command, `HANDOFF_DB_PATH`, health check, no `FILL:` placeholders) and `DEMO.md` (approved AC IDs only).
  - **Verify:**
    ```bash
    .venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest -v
    ```
