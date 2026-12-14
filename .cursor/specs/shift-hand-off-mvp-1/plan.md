# Shift Handoff Log (MVP 1) — Technical Plan

- **Status:** `approved`
- **Spec:** `.cursor/specs/shift-hand-off-mvp-1/spec.md`
- **Requirements:** `.cursor/specs/shift-hand-off-mvp-1/requirements.md`
- **Target Stack:** Python 3.13, FastAPI, Pydantic v2, SQLite 3 (WAL mode), `pytest` + `httpx`, managed via `uv` and `pyproject.toml`

---

## 1. Codebase Inspection Findings

- **Greenfield layout & reuse check:** Neither `src/` nor `tests/` exists yet, and there is no `pyproject.toml` or `requirements.txt`. There are no existing application DB sessions, HTTP clients, or utility modules to reuse—the only existing Python file is `capture/hk-capture.py`, which is hackathon hook-telemetry instrumentation and must remain decoupled from the service. Existing repository files are starter-kit scaffolds (`specs/00-principles.md`, `specs/NN-feature.md`, `specs/plan.md`, `EVAL.md`, `DEPLOY.md`, `DEMO.md`, `PULL_REQUEST_TEMPLATE.md`) plus `.cursor/specs/shift-hand-off-mvp-1/requirements.md` and `.cursor/specs/shift-hand-off-mvp-1/spec.md`.
- **Environment:** `.venv` is an empty Python `3.13.12` virtual environment without `pip`; `uv` is available at `/opt/homebrew/bin/uv` and will be used to install dependencies into `.venv`.
- **SDD workflow requirement:** Before the first implementation commit for each task, the corresponding spec (`specs/handoff-create.md`, `specs/handoff-list.md`, `specs/handoff-export.md`) and `EVAL.md` row must be finalized and registered via `practice.register_task`, with returned `Spec:` and `Practice:` commit trailers preserved on commits.

---

## 2. Architecture & Request Flow

```mermaid
flowchart LR
    Client["HTTP Client / pytest TestClient"] --> App["FastAPI App (main.py)"]
    App --> Routes["Route Handlers (routes.py)"]
    App --> ErrHandlers["Exception Handlers (400 / 404 / 405 / 503 / 500)"]
    Routes --> Schemas["Pydantic v2 Schemas & Validators"]
    Routes --> Service["HandoffService (service.py)"]
    Service --> Formatter["Briefing Formatter (export_formatter.py)"]
    Service --> Repo["HandoffRepository (repository.py)"]
    Repo --> DB["SQLite WAL File (HANDOFF_DB_PATH)"]
```

---

## 3. Exact File Paths & Responsibilities

### Project Configuration

- `pyproject.toml` — Package metadata (`shift-handoff`), `src/` layout, runtime/dev dependencies, and `[tool.pytest.ini_options]` (`pythonpath = ["src"]`, `testpaths = ["tests"]`, `addopts = ["--import-mode=importlib"]`).

### Application Package (`src/shift_handoff/`)

- `src/shift_handoff/__init__.py` — Exports `create_app`.
- `src/shift_handoff/config.py` — Immutable `Settings` dataclass loading `HANDOFF_DB_PATH` (default `./handoffs.db`) and `sqlite_busy_timeout_ms` (default `5000`).
- `src/shift_handoff/errors.py` — `DomainValidationError(ValueError)`, `StorageError(RuntimeError)`, and `register_exception_handlers(app)` overriding FastAPI's `422` to uniform `400 Bad Request` `ErrorResponse` payloads plus `404`/`405`/`503`/`500` handlers.
- `src/shift_handoff/validators.py` — Pure validation & normalization helpers for timezone-aware ISO-8601 UTC timestamps, `Severity`, `limit`, `ExportFormat`, and export window resolution (`since`/`until`/`hours`).
- `src/shift_handoff/schemas.py` — Pydantic v2 models (`HandoffCreateRequest`, `HandoffRecord`, `HandoffListResponse`, `ExportPeriod`, `HandoffExportResponse`, `HealthResponse`, `ErrorDetail`, `ErrorResponse`).
- `src/shift_handoff/repository.py` — SQLite connection lifecycle (`WAL`, `busy_timeout=5000`, `synchronous=NORMAL`), table/index auto-initialization, health check, atomic insert, and parameterized list/export queries.
- `src/shift_handoff/export_formatter.py` — Pure Markdown and JSON shift briefing formatters (including multiline summary indentation and empty-window output).
- `src/shift_handoff/service.py` — `HandoffService` orchestrating UUIDv4 generation, default UTC clock, filter/window validation, repository access, and export formatting.
- `src/shift_handoff/routes.py` — `APIRouter` exposing `GET /health`, `POST /handoffs`, `GET /handoffs`, and `GET /handoffs/export`.
- `src/shift_handoff/main.py` — `create_app(settings=None, clock=None) -> FastAPI` factory with lifespan DB initialization and module-level `app` for `uvicorn shift_handoff.main:app`.

### Test Suite (`tests/` — 1:1 Mirror of `src/shift_handoff/`)

- `tests/conftest.py` — Shared fixtures (`tmp_db_path`, `fixed_now`, `settings`, `repository`, `service`, `app`, `client`, `make_handoff`, `count_rows`).
- `tests/shift_handoff/test_config.py` — Mirrors `src/shift_handoff/config.py` (`HANDOFF_DB_PATH` default and env override).
- `tests/shift_handoff/test_errors.py` — Mirrors `src/shift_handoff/errors.py` (`400`/`404`/`405`/`503`/`500` handlers, `ErrorResponse` envelope, no leaked tracebacks).
- `tests/shift_handoff/test_validators.py` — Mirrors `src/shift_handoff/validators.py` (UTC parsing/formatting, strict enum/limit validation, export window resolution).
- `tests/shift_handoff/test_schemas.py` — Mirrors `src/shift_handoff/schemas.py` (`HandoffCreateRequest` strict types, trimming, lengths, `extra="forbid"`, timestamp normalization).
- `tests/shift_handoff/test_repository.py` — Mirrors `src/shift_handoff/repository.py` (SQLite `_connect()`, WAL init, atomic insert, tie-breaking `seq`, inclusive filters, `StorageError` wrapping).
- `tests/shift_handoff/test_export_formatter.py` — Mirrors `src/shift_handoff/export_formatter.py` (Markdown multiline indentation, empty-window template, JSON briefing structure).
- `tests/shift_handoff/test_service.py` — Mirrors `src/shift_handoff/service.py` (UUIDv4 generation, default clock, window/filter orchestration).
- `tests/shift_handoff/test_routes.py` — Mirrors `src/shift_handoff/routes.py` (HTTP end-to-end tests for `GET /health`, `AC-HANDOFF-CREATE-1..3`, `AC-HANDOFF-LIST-1..3`, `AC-HANDOFF-EXPORT-1..2`).
- `tests/shift_handoff/test_main.py` — Mirrors `src/shift_handoff/main.py` (`create_app` factory, lifespan DB auto-init, restart durability across fresh app instances).

---

## 4. Dependencies (`pyproject.toml`)

### Runtime Dependencies

- `fastapi>=0.115,<1.0`
- `uvicorn>=0.32,<1.0` (plain `uvicorn` without `[standard]` extra—avoids pulling unused `uvloop`, `httptools`, `websockets`, `watchfiles`, `PyYAML`, and `python-dotenv`)
- `pydantic>=2.9,<3.0`
- Python 3.13 standard library only for persistence and domain primitives (`sqlite3`, `uuid`, `datetime`, `pathlib`, `os`, `math`, `contextlib`, `dataclasses`)

### Development / Test Dependencies (`[project.optional-dependencies] dev`)

- `pytest>=8.3,<9.0`
- `httpx>=0.27,<1.0` (required by `fastapi.testclient.TestClient`)

### Installation & Local Run Commands

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn shift_handoff.main:app --host 127.0.0.1 --port 8000
.venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest -q
```

---

## 5. Pydantic v2 Schemas (`src/shift_handoff/schemas.py`)

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, StrictStr, field_validator

Severity = Literal["info", "warning", "critical"]
ExportFormat = Literal["markdown", "json"]


class ErrorDetail(BaseModel):
    field: str
    reason: str


class ErrorResponse(BaseModel):
    error: str
    message: str
    details: list[ErrorDetail] = []


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class HandoffCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author_id: StrictStr
    severity: Severity
    summary: StrictStr
    timestamp: StrictStr | None = None

    @field_validator("author_id")
    @classmethod
    def validate_author_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("author_id must not be empty or whitespace-only")
        if len(trimmed) > 100:
            raise ValueError("author_id must be at most 100 characters")
        return trimmed

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("summary must not be empty or whitespace-only")
        if len(trimmed) > 1000:
            raise ValueError("summary must be at most 1000 characters")
        return trimmed

    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, value: str | None) -> str | None:
        if value is None:
            return None
        # Delegates to validators.parse_utc_timestamp + format_utc_timestamp
        ...


class HandoffRecord(BaseModel):
    id: str
    author_id: str
    timestamp: str
    severity: Severity
    summary: str


class HandoffListResponse(BaseModel):
    items: list[HandoffRecord]
    count: int
    limit: int


class ExportPeriod(BaseModel):
    since: str
    until: str


class HandoffExportResponse(BaseModel):
    title: str = "Shift Handoff Briefing"
    period: ExportPeriod
    count: int
    handoffs: list[HandoffRecord]
```

---

## 6. Module Function & Method Signatures

### `src/shift_handoff/config.py`

```python
@dataclass(frozen=True)
class Settings:
    db_path: Path
    sqlite_busy_timeout_ms: int = 5000

def load_settings() -> Settings: ...
```

- Reads `HANDOFF_DB_PATH` from `os.environ` (default: `./handoffs.db`).

### `src/shift_handoff/errors.py`

```python
class DomainValidationError(ValueError):
    def __init__(self, details: list[ErrorDetail], message: str = "Invalid request parameters") -> None: ...

class StorageError(RuntimeError):
    def __init__(self, message: str = "Storage backend is currently unavailable") -> None: ...

def register_exception_handlers(app: FastAPI) -> None: ...
```

- Exception handler mapping:
  - `RequestValidationError` -> HTTP `400` (`error="invalid_json"` when `type == "json_invalid"`, otherwise `error="validation_error"`, all errors normalized into `details: [{"field", "reason"}]`).
  - `DomainValidationError` -> HTTP `400` (`error="validation_error"`).
  - `StorageError` -> HTTP `503` (`error="storage_unavailable"`).
  - `StarletteHTTPException` -> `404` (`error="not_found"`), `405` (`error="method_not_allowed"`), or mapped status with `ErrorResponse`.
  - Unhandled `Exception` -> HTTP `500` (`error="internal_error"`, generic message, never exposes stack traces).

### `src/shift_handoff/validators.py`

```python
ALLOWED_SEVERITIES: frozenset[str] = frozenset({"info", "warning", "critical"})
ALLOWED_EXPORT_FORMATS: frozenset[str] = frozenset({"markdown", "json"})

def format_utc_timestamp(dt: datetime) -> str: ...
def parse_utc_timestamp(raw: str, field_name: str) -> datetime: ...
def parse_optional_severity(raw: str | None, field_name: str = "severity") -> Severity | None: ...
def parse_limit(raw: str | None, *, default: int = 50, min_val: int = 1, max_val: int = 200) -> int: ...
def parse_export_format(raw: str | None) -> ExportFormat: ...
def parse_positive_hours(raw: str, *, max_hours: float = 8760.0) -> float: ...
def resolve_export_window(
    *,
    since: str | None,
    until: str | None,
    hours: str | None,
    now_utc: datetime,
) -> tuple[datetime, datetime]: ...
```

- `format_utc_timestamp` always outputs fixed-width 27-character UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SS.ffffffZ`) so SQLite lexicographical ordering equals exact chronological ordering.
- `parse_utc_timestamp` rejects date-only strings (must contain `"T"` or `"t"`), naive datetimes (`dt.tzinfo is None or dt.utcoffset() is None`), and malformed ISO-8601 strings by raising `DomainValidationError`.
- `parse_limit` rejects booleans, floats, empty strings, non-integers, `< 1`, and `> 200`.
- `resolve_export_window` enforces:
  1. `hours` cannot be combined with `since` or `until` (`DomainValidationError`).
  2. `hours` alone -> `(now_utc - timedelta(hours=h), now_utc)` with `0 < h <= 8760` and `math.isfinite(h)`.
  3. None of `since`, `until`, `hours` -> `(now_utc - timedelta(hours=24), now_utc)`.
  4. Both `since` and `until` -> validates `since_dt <= until_dt`.
  5. Only `since` -> `until_dt = now_utc`, validates `since_dt <= until_dt`.
  6. Only `until` -> `since_dt = until_dt - timedelta(hours=24)`.

### `src/shift_handoff/repository.py`

```python
class HandoffRepository:
    def __init__(self, db_path: Path, busy_timeout_ms: int = 5000) -> None: ...
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]: ...
    def initialize(self) -> None: ...
    def check_health(self) -> None: ...
    def insert(self, record: HandoffRecord) -> HandoffRecord: ...
    def list_handoffs(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        severity: Severity | None = None,
        limit: int | None = None,
        ascending: bool = False,
    ) -> list[HandoffRecord]: ...
```

- SQLite schema initialized idempotently:
  ```sql
  CREATE TABLE IF NOT EXISTS handoffs (
      seq INTEGER PRIMARY KEY AUTOINCREMENT,
      id TEXT NOT NULL UNIQUE,
      author_id TEXT NOT NULL,
      timestamp TEXT NOT NULL,
      severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
      summary TEXT NOT NULL
  );
  CREATE INDEX IF NOT EXISTS idx_handoffs_timestamp_seq
      ON handoffs (timestamp DESC, seq DESC);
  CREATE INDEX IF NOT EXISTS idx_handoffs_severity_timestamp
      ON handoffs (severity, timestamp DESC);
  ```
- `_connect()` centralizes connection lifecycle across all repository methods: opens `sqlite3.connect(self.db_path)`, configures `row_factory = sqlite3.Row`, `PRAGMA busy_timeout=<ms>;`, and `PRAGMA synchronous=NORMAL;`, commits on success, rolls back on error, closes cleanly, and wraps any `sqlite3.Error` as `StorageError`.
- `initialize()` creates the parent directory if needed and runs `PRAGMA journal_mode=WAL;` once alongside schema/index creation.

### `src/shift_handoff/export_formatter.py`

```python
def format_markdown_briefing(
    handoffs: list[HandoffRecord],
    *,
    since: str,
    until: str,
    title: str = "Shift Handoff Briefing",
) -> str: ...

def format_json_briefing(
    handoffs: list[HandoffRecord],
    *,
    since: str,
    until: str,
    title: str = "Shift Handoff Briefing",
) -> HandoffExportResponse: ...
```

- Markdown lines:
  - Header: `# Shift Handoff Briefing`, blank line, `**Period:** <since> to <until>`, `**Total handoffs:** <count>`, blank line.
  - When empty: `No handoffs recorded in this period.\n`
  - When non-empty: one bullet per entry `- **[<SEVERITY_UPPER>]** \`<timestamp>\` (<author_id>): <indented_summary>`, where `\r\n`/`\r` normalize to `\n` and continuation lines are prefixed with two spaces (`\n  `).

### `src/shift_handoff/service.py`

```python
Clock = Callable[[], datetime]

class HandoffService:
    def __init__(self, repository: HandoffRepository, clock: Clock | None = None) -> None: ...
    def create_handoff(self, payload: HandoffCreateRequest) -> HandoffRecord: ...
    def list_handoffs(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        severity: str | None = None,
        limit: str | None = None,
    ) -> HandoffListResponse: ...
    def export_briefing(
        self,
        *,
        export_format: str | None = None,
        since: str | None = None,
        until: str | None = None,
        hours: str | None = None,
        severity: str | None = None,
    ) -> tuple[ExportFormat, str | HandoffExportResponse]: ...
```

### `src/shift_handoff/routes.py` & `src/shift_handoff/main.py`

```python
def build_router(service: HandoffService, repository: HandoffRepository) -> APIRouter: ...
def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI: ...
```

- Endpoints:
  - `GET /health` -> `200 OK` (`HealthResponse`) or `503` (`ErrorResponse`).
  - `POST /handoffs` -> `201 Created` (`HandoffRecord`) or `400` (`ErrorResponse`).
  - `GET /handoffs` -> `200 OK` (`HandoffListResponse`) or `400` (`ErrorResponse`), accepting `since`, `until`, `severity`, `limit` as `str | None = Query(default=None)` for uniform strict validation.
  - `GET /handoffs/export` -> `200 OK` (`PlainTextResponse` with `media_type="text/markdown; charset=utf-8"` or `JSONResponse` with `HandoffExportResponse`) or `400` (`ErrorResponse`), accepting `format`, `since`, `until`, `hours`, `severity` as `str | None = Query(default=None)`.

---

## 7. Pytest Fixtures & Test Cases

### Shared Fixtures (`tests/conftest.py`)

- `tmp_db_path(tmp_path: Path) -> Path`: returns `tmp_path / "handoffs.db"`.
- `fixed_now() -> datetime`: returns `datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)`.
- `settings(tmp_db_path: Path) -> Settings`: `Settings(db_path=tmp_db_path)`.
- `repository(settings: Settings) -> HandoffRepository`: initialized repository instance.
- `service(repository: HandoffRepository, fixed_now: datetime) -> HandoffService`: deterministic-clock service instance.
- `app(settings: Settings, fixed_now: datetime) -> FastAPI`: app created via `create_app(settings=settings, clock=lambda: fixed_now)`.
- `client(app: FastAPI) -> Iterator[TestClient]`: context-managed `TestClient(app)` so FastAPI lifespan runs.
- `make_handoff(client: TestClient)`: factory helper posting valid handoffs with overrideable fields and asserting `201`.
- `count_rows(tmp_db_path: Path) -> Callable[[], int]`: direct `sqlite3` `SELECT COUNT(*) FROM handoffs` check to verify zero partial rows after rejected requests.

### Test Case Matrix (Mirrors `src/shift_handoff/`)

#### `tests/shift_handoff/test_config.py`
- `test_load_settings_default_db_path` (`./handoffs.db`, `sqlite_busy_timeout_ms == 5000`).
- `test_load_settings_env_override` (`HANDOFF_DB_PATH` respected via `monkeypatch`).

#### `tests/shift_handoff/test_validators.py`
- `test_parse_utc_timestamp_normalizes_offsets` (`+05:30`, `-04:00`, `Z` -> UTC).
- `test_parse_utc_timestamp_rejects_naive_date_only_and_space_corrupted_offset` (raises `DomainValidationError`, which is a `ValueError`, including unencoded `+` decoded as space `"2026-12-14T10:00:00 05:30"`).
- `test_parse_limit_and_severity_strict_validation` (booleans, floats, empty strings, out-of-range limits, wrong-case severity).
- `test_resolve_export_window_default_and_variants` (default 24h, `hours`, `since`+`until`, `since`-only, `until`-only).
- `test_resolve_export_window_rejects_conflicts_future_since_and_invalid_hours` (`hours` + `since`, `hours` + `until`, `since > until`, future `since > now_utc` when `until` omitted, `hours=0`, `-1`, `NaN`, `inf`, `8761`, `"abc"`).

#### `tests/shift_handoff/test_schemas.py`
- `test_create_request_trims_and_accepts_boundary_lengths` (`author_id == 100`, `summary == 1000`).
- `test_create_request_rejects_extra_fields_strict_types_and_whitespace` (`extra="forbid"`, `StrictStr`, empty/whitespace, `101` author, `1001` summary).
- `test_create_request_timestamp_normalization_and_naive_rejection`.

#### `tests/shift_handoff/test_repository.py`
- `test_initialize_creates_parent_dir_wal_mode_and_indexes`.
- `test_insert_and_list_ordering_with_seq_tiebreaker` (`DESC` and `ASC`).
- `test_list_inclusive_time_and_severity_filters_and_limit`.
- `test_sqlite_operational_error_raises_storage_error_and_rolls_back`.

#### `tests/shift_handoff/test_export_formatter.py`
- `test_format_markdown_briefing_renders_entries_and_indents_multiline_summaries`.
- `test_format_markdown_briefing_empty_window_structure`.
- `test_format_json_briefing_populated_and_empty_window`.

#### `tests/shift_handoff/test_service.py`
- `test_service_create_uses_injected_clock_and_generates_distinct_uuidv4s`.
- `test_service_list_and_export_delegate_validation_and_formatting`.

#### `tests/shift_handoff/test_errors.py`
- `test_request_validation_error_returns_400_validation_error_and_invalid_json`.
- `test_storage_error_on_create_list_export_health_returns_503_without_traceback`.
- `test_unknown_route_returns_404_and_unsupported_method_returns_405`.
- `test_unhandled_exception_returns_500_internal_error_without_traceback`.

#### `tests/shift_handoff/test_routes.py` (`AC-HANDOFF-CREATE-1..3`, `AC-HANDOFF-LIST-1..3`, `AC-HANDOFF-EXPORT-1..2`)
- `TestHealthRoute`:
  - `test_health_returns_200_ok`
  - `test_health_returns_503_on_sqlite_operational_error`
- `TestCreateHandoffRoute` (`AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3`):
  - `test_create_valid_handoff_returns_201_and_uuidv4` (`AC-HANDOFF-CREATE-1`)
  - `test_create_omitted_timestamp_defaults_to_server_utc` (`AC-HANDOFF-CREATE-1`)
  - `test_create_normalizes_non_utc_offset_to_utc` (`AC-HANDOFF-CREATE-1`)
  - `test_create_duplicate_submissions_produce_distinct_ids` (`AC-HANDOFF-CREATE-1`)
  - `test_create_boundary_lengths_100_author_and_1000_summary_succeed` (`AC-HANDOFF-CREATE-1`)
  - `test_create_preserves_multiline_unicode_and_markdown_chars` (`AC-HANDOFF-CREATE-1`)
  - `test_create_missing_required_fields_returns_400_no_partial_row` (parametrized across `author_id`, `severity`, `summary`) (`AC-HANDOFF-CREATE-2`)
  - `test_create_rejects_empty_whitespace_and_overlength_fields` (`""`, `"   "`, `101` author, `1001` summary) (`AC-HANDOFF-CREATE-2`)
  - `test_create_rejects_wrong_types_extra_fields_naive_ts_and_malformed_json` (`author_id: 123`, `summary: true`, `severity: null`, list body, extra key, naive timestamp, invalid JSON) (`AC-HANDOFF-CREATE-2`)
  - `test_create_accepts_all_valid_severities` (`info`, `warning`, `critical`) (`AC-HANDOFF-CREATE-3`)
  - `test_create_rejects_invalid_severity_values` (`urgent`, `INFO`, `Warning`, `""`, `None`, `1`) and leaves DB count unchanged (`AC-HANDOFF-CREATE-3`)
- `TestListHandoffsRoute` (`AC-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-2`, `AC-HANDOFF-LIST-3`):
  - `test_list_empty_db_returns_empty_envelope` (`AC-HANDOFF-LIST-1`)
  - `test_list_default_limit_50_and_newest_first_with_seq_tiebreaker` (`AC-HANDOFF-LIST-1`)
  - `test_list_custom_limit_boundaries_and_invalid_limits` (`1`, `10`, `200` succeed; `0`, `-1`, `201`, `abc`, `true` -> `400`) (`AC-HANDOFF-LIST-1`)
  - `test_list_filter_by_severity_and_combined_filters` (`AC-HANDOFF-LIST-2`)
  - `test_list_rejects_invalid_severity_with_400` (`urgent`, `INFO`, `""`) (`AC-HANDOFF-LIST-2`)
  - `test_list_time_window_inclusive_bounds_and_offset_normalization` (`timestamp == since`, `timestamp == until`, `since == until`, `%2B05:30`) (`AC-HANDOFF-LIST-3`)
  - `test_list_invalid_time_params_unencoded_plus_and_inverted_range_return_400` (`not-a-date`, naive, date-only, unencoded `+` query offset `?since=2026-12-14T10:00:00+05:30`, `since > until`) (`AC-HANDOFF-LIST-3`)
- `TestExportHandoffsRoute` (`AC-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-2`):
  - `test_export_default_markdown_24h_chronological_order_and_seq_tiebreaker` (`AC-HANDOFF-EXPORT-1`)
  - `test_export_has_no_50_row_cap` (60 entries in window -> all 60 exported) (`AC-HANDOFF-EXPORT-1`)
  - `test_export_window_variants_and_severity_filter` (`hours=6`, explicit `since`/`until` inclusive bounds, `since`-only, `until`-only, `%2B05:30`, `&severity=critical`) (`AC-HANDOFF-EXPORT-1`)
  - `test_export_json_format_matches_schema_order_and_preserves_raw_newlines` (`AC-HANDOFF-EXPORT-1`)
  - `test_export_markdown_indents_multiline_summaries` (`AC-HANDOFF-EXPORT-1`)
  - `test_export_rejects_invalid_params_with_400` (`format=csv`, `format=MARKDOWN`, `hours=0`, `hours=-5`, `hours=NaN`, `hours=inf`, `hours=8761`, `hours=abc`, `hours=24&since=...`, `hours=24&until=...`, `since > until`, future `since`, unencoded `+` offset, bad timestamp, bad severity) (`AC-HANDOFF-EXPORT-1`)
  - `test_export_empty_window_markdown_returns_200_structure` (`AC-HANDOFF-EXPORT-2`)
  - `test_export_empty_window_json_returns_200_structure` (`AC-HANDOFF-EXPORT-2`)

#### `tests/shift_handoff/test_main.py`
- `test_create_app_initializes_db_on_lifespan_startup`
- `test_handoffs_persist_across_app_restart` (`AC-HANDOFF-CREATE-1` durability check with a fresh `create_app` instance pointing to the same `tmp_db_path`)

---

## 8. Implementation Sequence

1. Approve task specs (`specs/handoff-create.md`, `specs/handoff-list.md`, `specs/handoff-export.md`, `specs/plan.md`) and populate `EVAL.md`.
2. Register each task via `practice.register_task` **before** its first implementation commit.
3. Scaffold `pyproject.toml`, install dependencies into `.venv` via `uv`, and implement shared core (`config.py`, `errors.py`, `validators.py`, `schemas.py`, `repository.py`, `main.py`).
4. Implement & verify Task 1 (`POST /handoffs`, `GET /health`), Task 2 (`GET /handoffs`), and Task 3 (`GET /handoffs/export`) in task-scoped slices with `.venv/bin/python3 capture/hk-capture.py test -- .venv/bin/pytest -q`.
