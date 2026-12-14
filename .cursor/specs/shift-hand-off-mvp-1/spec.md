# Shift Handoff Log — Technical Specification (MVP 1)

- **Status:** `approved`
- **Target Stack:** Python 3.13, FastAPI, Pydantic v2, SQLite 3 (WAL mode)
- **Source Requirements:** `.cursor/specs/shift-hand-off-mvp-1/requirements.md`
- **Traceability IDs:**
  - Create: `REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3`
  - List: `REQ-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-2`, `AC-HANDOFF-LIST-3`
  - Export: `REQ-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-2`

---

## 1. Goal & Non-Goals

### Goal

Build a minimal, local-first HTTP service (**Shift Handoff Log**) backed by a single SQLite database file so teammates ending a shift or focus block can record handoff notes, and incoming teammates can list, filter, and export a concise shift briefing.

### In Scope (MVP 1 — Core Tasks 1–3)

1. **Create handoff (`POST /handoffs`):** Validate and durably persist a shift handoff entry with a stable UUIDv4 identifier and normalized UTC timestamp.
2. **List & filter handoffs (`GET /handoffs`):** Query persisted entries newest-first with optional inclusive time range (`since`, `until`), severity filter, and bounded `limit`.
3. **Export shift briefing (`GET /handoffs/export`):** Generate a chronological Markdown (default) or JSON shift briefing for a requested or default (last 24 hours) time window, including graceful empty-window output.
4. **Health check (`GET /health`):** Lightweight liveness/readiness endpoint verifying SQLite connectivity for local run verification and `DEPLOY.md`.
5. **Durability & local execution:** Data survives process restart in a configurable SQLite file (`HANDOFF_DB_PATH`, default `./handoffs.db`), initialized automatically on startup with WAL mode and busy timeout.

### Non-Goals (Explicitly Excluded)

- **Update / Delete / Get-by-ID endpoints:** Handoffs are append-only in MVP 1 (`PUT`, `PATCH`, `DELETE`, `GET /handoffs/{id}` are out of scope).
- **UI & Auth stub (Task 4):** No HTML frontend, authentication, authorization, or user management in MVP 1 (Task 4 UI remains an optional post-MVP stretch without an auth stub).
- **Multi-tenancy & external integrations:** No accounts, tenant isolation, external DB servers, message queues, or hackathon platform API calls.
- **Cursor/offset pagination & full-text search:** List queries use a bounded `limit` only; no `offset`, `cursor`, or substring search parameter.
- **Deduplication / idempotency keys:** Repeated identical submissions are stored as distinct handoff entries.
- **Production SLAs / HA:** Single-machine `localhost` deployment only.

---

## 2. Input / Output Contracts

### 2.1 Shared Domain Types & Conventions

| Type / Concept | Python Type | Rules / Constraints |
| --- | --- | --- |
| `Severity` | `Literal["info", "warning", "critical"]` | Case-sensitive enum. `"INFO"`, `"Warning"`, `""`, etc. are invalid. |
| `HandoffId` | `str` (UUIDv4 canonical lowercase) | Server-generated via `uuid.uuid4()` (36 chars, e.g. `"550e8400-e29b-41d4-a716-446655440000"`). |
| `UTCTimestamp` | `str` (serialized) / `datetime` (internal, `tzinfo=timezone.utc`) | Accepted inputs must be valid ISO-8601 strings **with explicit timezone** (`Z` or `±HH:MM`). Naive timestamps (e.g. `"2026-12-14T10:00:00"`) and date-only strings (e.g. `"2026-12-14"`) are rejected. Non-UTC offsets are converted to UTC. Serialized canonically as `YYYY-MM-DDTHH:MM:SS.ffffffZ` (or `YYYY-MM-DDTHH:MM:SSZ` when microseconds are zero; stored in SQLite as fixed-width 27-char UTC ISO string `YYYY-MM-DDTHH:MM:SS.ffffffZ` so lexicographical sort equals chronological sort). |
| `ErrorDetail` | `dict[str, str]` | `{"field": str, "reason": str}` |
| `ErrorResponse` | `dict[str, Any]` | `{"error": str, "message": str, "details": list[ErrorDetail]}` |

#### Canonical `HandoffRecord` Output Shape

```python
class HandoffRecord(BaseModel):
    id: str                  # UUIDv4 string
    author_id: str           # Trimmed non-empty string, 1..100 chars
    timestamp: str           # Canonical UTC ISO-8601 ending in "Z"
    severity: Literal["info", "warning", "critical"]
    summary: str             # Non-empty string, 1..1000 chars
```

#### SQLite Storage Schema (`handoffs` table)

- `seq INTEGER PRIMARY KEY AUTOINCREMENT` — internal monotonic insertion sequence for deterministic tie-breaking (not exposed in JSON responses).
- `id TEXT NOT NULL UNIQUE` — UUIDv4 string.
- `author_id TEXT NOT NULL`
- `timestamp TEXT NOT NULL` — fixed-width UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SS.ffffffZ`).
- `severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical'))`
- `summary TEXT NOT NULL`
- Index: `CREATE INDEX IF NOT EXISTS idx_handoffs_timestamp_seq ON handoffs (timestamp DESC, seq DESC)` and `CREATE INDEX IF NOT EXISTS idx_handoffs_severity_timestamp ON handoffs (severity, timestamp DESC)`.
- Pragmas on connection: `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`, `PRAGMA synchronous=NORMAL;`.
- Configuration: `HANDOFF_DB_PATH` environment variable (default: `./handoffs.db`). Parent directory is created if missing.

---

### 2.2 Health Check — `GET /health`

- **Request:** No parameters.
- **Success Response (`200 OK`, `application/json`):**
  ```json
  {"status": "ok"}
  ```
- **Failure Response (`503 Service Unavailable`, `application/json`):** Returned if SQLite cannot be opened or queried (`SELECT 1`).

---

### 2.3 Task 1: Create Handoff — `POST /handoffs`

Traceability: `REQ-HANDOFF-CREATE-1`, `REQ-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-1`, `AC-HANDOFF-CREATE-2`, `AC-HANDOFF-CREATE-3`.

#### Request Body (`application/json`, `extra="forbid"`)

| Field | Python Type | Required | Constraints |
| --- | --- | --- | --- |
| `author_id` | `str` | Yes | Must be a JSON string (strict—ints/bools rejected). Stripped of leading/trailing whitespace; resulting length `1 <= len(author_id) <= 100`. |
| `severity` | `Literal["info", "warning", "critical"]` | Yes | Case-sensitive exact match. |
| `summary` | `str` | Yes | Must be a JSON string. Cannot be empty or whitespace-only (`summary.strip() != ""`). Length of raw string (or trimmed—leading/trailing whitespace stripped) `1 <= len(summary) <= 1000` Unicode code points. Internal newlines are permitted. |
| `timestamp` | `str \| None` | No (default `None`) | If omitted or `null`, defaults to current server UTC time. If provided, must be a timezone-aware ISO-8601 string; normalized to UTC. |

Unknown/extra JSON keys are rejected with `400 Bad Request`.

#### Success Response (`201 Created`, `application/json`)

Returns the persisted `HandoffRecord`:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "author_id": "alice",
  "timestamp": "2026-12-14T10:30:00.000000Z",
  "severity": "warning",
  "summary": "Cache warm-up job retried twice; monitor Redis memory."
}
```

---

### 2.4 Task 2: List & Filter Handoffs — `GET /handoffs`

Traceability: `REQ-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-1`, `AC-HANDOFF-LIST-2`, `AC-HANDOFF-LIST-3`.

#### Query Parameters

| Param | Python Type | Required | Default | Constraints |
| --- | --- | --- | --- | --- |
| `since` | `str \| None` | No | `None` | Timezone-aware ISO-8601 timestamp, normalized to UTC. Inclusive lower bound (`timestamp >= since`). |
| `until` | `str \| None` | No | `None` | Timezone-aware ISO-8601 timestamp, normalized to UTC. Inclusive upper bound (`timestamp <= until`). |
| `severity` | `Literal["info", "warning", "critical"] \| None` | No | `None` | Case-sensitive exact match. Empty string `?severity=` is rejected with `400`. |
| `limit` | `int` | No | `50` | Integer in range `1 <= limit <= 200`. Non-integers, booleans, `<= 0`, or `> 200` rejected with `400`. |

Cross-field constraint: If both `since` and `until` are supplied, `since <= until` is required; otherwise return `400 Bad Request`.

#### Ordering

Newest-first: `ORDER BY timestamp DESC, seq DESC`.

#### Success Response (`200 OK`, `application/json`)

```python
class HandoffListResponse(BaseModel):
    items: list[HandoffRecord]
    count: int   # Equals len(items)
    limit: int   # Effective limit applied (1..200)
```

Example:

```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "author_id": "alice",
      "timestamp": "2026-12-14T10:30:00.000000Z",
      "severity": "warning",
      "summary": "Cache warm-up job retried twice; monitor Redis memory."
    }
  ],
  "count": 1,
  "limit": 50
}
```

---

### 2.5 Task 3: Export Shift Briefing — `GET /handoffs/export`

Traceability: `REQ-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-1`, `AC-HANDOFF-EXPORT-2`.

#### Query Parameters

| Param | Python Type | Required | Default | Constraints |
| --- | --- | --- | --- | --- |
| `format` | `Literal["markdown", "json"]` | No | `"markdown"` | Case-sensitive. Any other value returns `400 Bad Request`. |
| `since` | `str \| None` | No | Computed | Timezone-aware ISO-8601 timestamp, inclusive (`timestamp >= since`). Cannot be combined with `hours`. |
| `until` | `str \| None` | No | Computed | Timezone-aware ISO-8601 timestamp, inclusive (`timestamp <= until`). Cannot be combined with `hours`. |
| `hours` | `float \| None` | No | `None` | Finite number with `0 < hours <= 8760` (up to 1 year). Cannot be combined with `since` or `until`. |
| `severity` | `Literal["info", "warning", "critical"] \| None` | No | `None` | Optional case-sensitive severity filter. |

#### Time Window Resolution Rules

1. **`hours` supplied with `since` or `until`:** Reject with `400 Bad Request`.
2. **`hours` supplied alone:** `until = now_utc`, `since = until - timedelta(hours=hours)`.
3. **Neither `since`, `until`, nor `hours` supplied:** Default to last 24 hours (`until = now_utc`, `since = until - timedelta(hours=24)`).
4. **Both `since` and `until` supplied:** Validate `since <= until`; reject with `400` if `since > until`.
5. **Only `since` supplied:** `until = now_utc`; validate `since <= until` (reject with `400` if `since` is in the future relative to `now_utc`).
6. **Only `until` supplied:** `since = until - timedelta(hours=24)`.

#### Ordering & Completeness

- Chronological order (oldest-first): `ORDER BY timestamp ASC, seq ASC`.
- **No row cap:** Includes *all* matching handoffs inside the resolved `[since, until]` inclusive window.

#### Success Response — Markdown (`200 OK`, `Content-Type: text/markdown; charset=utf-8`)

Non-empty window:

```markdown
# Shift Handoff Briefing

**Period:** 2026-12-13T10:30:00.000000Z to 2026-12-14T10:30:00.000000Z
**Total handoffs:** 2

- **[INFO]** `2026-12-14T08:00:00.000000Z` (bob): Completed nightly DB vacuum.
- **[CRITICAL]** `2026-12-14T10:15:00.000000Z` (alice): Payment webhook retries spiking.
  Check dead-letter queue before deploying.
```

Formatting rules for Markdown safety:
- Each entry is rendered as `- **[SEVERITY_UPPER]** \`<timestamp>\` (<author_id>): <formatted_summary>`.
- Multiline summaries normalize `\r\n` / `\r` to `\n` and indent continuation lines with two spaces (`\n  `) so the Markdown bullet list structure remains valid.

Empty window (`200 OK`, `text/markdown; charset=utf-8`):

```markdown
# Shift Handoff Briefing

**Period:** 2026-12-13T10:30:00.000000Z to 2026-12-14T10:30:00.000000Z
**Total handoffs:** 0

No handoffs recorded in this period.
```

#### Success Response — JSON (`200 OK`, `Content-Type: application/json`)

```python
class ExportPeriod(BaseModel):
    since: str   # Resolved UTC ISO-8601
    until: str   # Resolved UTC ISO-8601

class HandoffExportResponse(BaseModel):
    title: str                        # "Shift Handoff Briefing"
    period: ExportPeriod
    count: int                        # Equals len(handoffs)
    handoffs: list[HandoffRecord]     # Empty list [] when no matches
```

---

## 3. Error & Edge Cases

### 3.1 Exception-to-HTTP Mapping Policy

FastAPI's default `RequestValidationError` (`422 Unprocessable Entity`) **must be overridden** with a custom exception handler so all client input errors return **`400 Bad Request`** with the uniform `ErrorResponse` schema.

| Layer / Condition | Internal Python Exception | HTTP Status | `error` Code | Notes |
| --- | --- | --- | --- | --- |
| Pydantic / FastAPI validation error | `RequestValidationError` / `ValidationError` | `400 Bad Request` | `"validation_error"` | Maps all field errors into `details: [{"field": ..., "reason": ...}]`. |
| Domain/service validation error (e.g. `since > until`, naive timestamp, `hours` + `since` conflict) | `DomainValidationError(ValueError)` | `400 Bad Request` | `"validation_error"` | Raised by service/validation helpers so unit tests can assert `ValueError` / `DomainValidationError` directly, and HTTP handler maps it to `400`. |
| Malformed JSON body / non-JSON body on `POST /handoffs` | `RequestValidationError` / `JSONDecodeError` | `400 Bad Request` | `"invalid_json"` | Returns clean `ErrorResponse`; never `500`. |
| Unknown route | Starlette `404` | `404 Not Found` | `"not_found"` | Standard JSON error body. |
| Unsupported HTTP method (e.g. `DELETE /handoffs`) | Starlette `405` | `405 Method Not Allowed` | `"method_not_allowed"` | Standard JSON error body. |
| SQLite lock timeout / read-only DB / disk I/O error | `StorageError` (wraps `sqlite3.OperationalError` / `sqlite3.DatabaseError`) | `503 Service Unavailable` | `"storage_unavailable"` | Transaction rolled back; no partial rows; no raw SQL/tracebacks leaked. |
| Unhandled unexpected error | `Exception` | `500 Internal Server Error` | `"internal_error"` | Generic message only; no stack trace in response body. |

### 3.2 Concrete Edge-Case Matrix

| Case | Endpoint | Expected Behavior |
| --- | --- | --- |
| Missing required field (`author_id`, `severity`, or `summary`) | `POST /handoffs` | `400` (`validation_error`); DB row count unchanged (atomic rollback / no partial insert). |
| Empty or whitespace-only `author_id` (`""`, `"   "`) or `summary` (`""`, `"\n\t  "`) | `POST /handoffs` | `400` (`validation_error`); nothing persisted. |
| `summary` length `== 1000` chars | `POST /handoffs` | `201 Created`; persisted intact. |
| `summary` length `== 1001` chars | `POST /handoffs` | `400` (`validation_error`); nothing persisted. |
| `author_id` length `== 100` vs `101` chars (after strip) | `POST /handoffs` | `100` → `201 Created`; `101` → `400` (`validation_error`). |
| Wrong JSON types (`author_id: 123`, `summary: true`, `severity: null`, body is `[]`) | `POST /handoffs` | `400` (`validation_error`); strict string typing prevents coercion of `123` → `"123"`. |
| Invalid `severity` (`"urgent"`, `"INFO"`, `"Warning"`, `""`) | `POST /handoffs`, `GET /handoffs`, `GET /handoffs/export` | `400` (`validation_error`). |
| Unknown extra JSON field (`{"extra": "x", ...}`) | `POST /handoffs` | `400` (`validation_error`). |
| Client `timestamp` with non-UTC offset (`"2026-12-14T16:00:00+05:30"`) | `POST /handoffs`, `GET /handoffs`, `GET /handoffs/export` | Accepted and converted to UTC (`"2026-12-14T10:30:00.000000Z"`). |
| Naive `timestamp` (`"2026-12-14T10:30:00"`) or date-only (`"2026-12-14"`) or garbage (`"not-a-date"`) | `POST /handoffs`, `GET /handoffs`, `GET /handoffs/export` | `400` (`validation_error`). |
| Duplicate submission (identical `author_id`, `severity`, `summary`, `timestamp`) | `POST /handoffs` | `201 Created` both times with two distinct UUIDv4 `id`s; both appear in list/export. |
| Empty database | `GET /handoffs` | `200 OK` with `{"items": [], "count": 0, "limit": 50}`. |
| Boundary equality (`timestamp == since` or `timestamp == until`, and `since == until`) | `GET /handoffs`, `GET /handoffs/export` | Included (inclusive bounds `[since, until]`). |
| Inverted time window (`since > until`) | `GET /handoffs`, `GET /handoffs/export` | `400` (`validation_error`). |
| `limit` boundary values (`1`, `200` vs `0`, `-1`, `201`, `"abc"`) | `GET /handoffs` | `1` and `200` → `200 OK`; `0`, `-1`, `201`, `"abc"` → `400` (`validation_error`). |
| Multiple records with identical `timestamp` | `GET /handoffs` / `GET /handoffs/export` | Deterministic order: `GET /handoffs` returns newer `seq` first (`seq DESC`); `GET /handoffs/export` returns earlier `seq` first (`seq ASC`). |
| `hours` invalid (`0`, `-5`, `NaN`, `inf`, `8761`, `"abc"`) or combined with `since`/`until` | `GET /handoffs/export` | `400` (`validation_error`). |
| Unsupported `format` (`?format=csv`, `?format=MARKDOWN`) | `GET /handoffs/export` | `400` (`validation_error`). |
| Multiline `summary` or Unicode / emoji / Markdown characters in `summary` | `POST /handoffs`, `GET /handoffs/export` | Stored verbatim (after trim); Markdown export indents continuation lines so list stays well-formed; JSON export preserves raw `\n`. |
| Empty window in export | `GET /handoffs/export` | `200 OK`; Markdown contains title, period, `**Total handoffs:** 0`, and `No handoffs recorded in this period.`; JSON has `count: 0`, `handoffs: []`. |
| Service restart (new FastAPI app / new DB connection pointing at same `HANDOFF_DB_PATH`) | All endpoints | Previously created handoffs remain retrievable with identical `id`s and fields. |
| SQLite lock contention / busy timeout exceeded / unwritable DB path | `POST /handoffs`, `GET /handoffs`, `GET /handoffs/export`, `GET /health` | `503 Service Unavailable` (`storage_unavailable`); no partial rows persisted. |
| URL-encoded `+` in query string offsets (`?since=2026-12-14T10:00:00%2B05:30` vs unencoded `+` decoded as space) | `GET /handoffs`, `GET /handoffs/export` | Properly URL-encoded `%2B05:30` parses cleanly; unencoded space-corrupted timestamp fails ISO parsing cleanly with `400` (never `500`). |

---

## 4. Acceptance Criteria (Testable `pytest` Mapping)

Each acceptance criterion below maps directly to concrete `pytest` assertions using FastAPI `TestClient` against a temporary SQLite database (`tmp_path / "test.db"` via `HANDOFF_DB_PATH`).

### Task 1 — Create Handoff (`specs/handoff-create.md`)

- **`AC-HANDOFF-CREATE-1` (Valid payload persisted with stable ID):**
  - `POST /handoffs` with valid `author_id`, `severity`, `summary` (and optional `timestamp`) returns `status_code == 201`.
  - Response JSON contains a valid UUIDv4 `id`, trimmed `author_id`, canonical UTC ISO-8601 `timestamp` ending in `"Z"`, `severity`, and `summary`.
  - When `timestamp` is omitted, server sets UTC timestamp within a tight tolerance of `datetime.now(timezone.utc)`.
  - When `timestamp` includes a non-UTC offset (e.g. `+05:30`), returned and stored `timestamp` is normalized to UTC.
  - Re-instantiating the app/repository against the same SQLite file still returns the exact record with the same `id` via `GET /handoffs`.
  - Submitting two identical payloads creates two distinct records with different UUIDv4 `id`s.
  - Boundary lengths (`summary` of 1000 chars, `author_id` of 100 chars) return `201`.

- **`AC-HANDOFF-CREATE-2` (Missing / invalid fields rejected without partial rows):**
  - Omitting any of `author_id`, `severity`, or `summary` returns `status_code == 400` with `{"error": "validation_error", "message": ..., "details": [...]}`.
  - Empty/whitespace-only `author_id` or `summary`, `summary` of 1001 chars, `author_id` of 101 chars, non-string types (`author_id: 123`), naive timestamps, extra unknown fields, and malformed JSON each return `status_code == 400`.
  - After any rejected `POST /handoffs`, querying SQLite confirms row count is unchanged (zero partial rows written).

- **`AC-HANDOFF-CREATE-3` (Severity enum enforced):**
  - Each of `"info"`, `"warning"`, `"critical"` returns `201`.
  - Invalid values (`"urgent"`, `"INFO"`, `"Warning"`, `""`, `None`, `1`) return `400` with a detail entry referencing `"severity"`, and no row is stored.

### Task 2 — List & Filter Handoffs (`specs/handoff-list.md`)

- **`AC-HANDOFF-LIST-1` (Default list returns recent entries newest-first up to documented limit):**
  - Empty DB returns `200` with `{"items": [], "count": 0, "limit": 50}`.
  - With >50 entries stored, `GET /handoffs` returns `200`, `len(items) == 50`, `count == 50`, `limit == 50`, ordered by `timestamp DESC` (and `seq DESC` on identical timestamps).
  - Passing `?limit=10` returns at most 10 newest entries with `limit == 10`; `?limit=200` succeeds; `?limit=0`, `?limit=-1`, `?limit=201`, `?limit=abc` return `400`.

- **`AC-HANDOFF-LIST-2` (Filter by severity returns only matching rows):**
  - `GET /handoffs?severity=warning` returns `200` with only `"warning"` entries (still ordered newest-first).
  - Combining `?severity=critical&since=...&until=...` applies AND semantics across all provided filters.
  - Invalid severity (`?severity=urgent`, `?severity=INFO`, `?severity=`) returns `400` (not `200 []` and never `500`).

- **`AC-HANDOFF-LIST-3` (Time filtering & invalid time parameters return clear `400` without `500`):**
  - Valid `?since=` and/or `?until=` return only records with `since <= timestamp <= until` (verifying exact boundary inclusivity when `timestamp == since`, `timestamp == until`, and `since == until`).
  - Non-UTC offset timestamps in `since`/`until` are normalized to UTC and matched accurately.
  - Malformed timestamps (`?since=not-a-date`), naive timestamps (`?since=2026-12-14T10:00:00`), date-only strings (`?until=2026-12-14`), and inverted windows (`since > until`) return `status_code == 400` with the standard `ErrorResponse` body (never `500`).

### Task 3 — Export Shift Briefing (`specs/handoff-export.md`)

- **`AC-HANDOFF-EXPORT-1` (Valid window export includes all matching handoffs in readable chronological order):**
  - Default `GET /handoffs/export` returns `200` with `Content-Type` starting with `text/markdown`, containing `# Shift Handoff Briefing`, the resolved 24-hour UTC period, `**Total handoffs:** N`, and one bullet per matching entry ordered oldest-first (`timestamp ASC, seq ASC`), each displaying uppercase severity, UTC timestamp, `author_id`, and `summary`.
  - Export returns *all* matching rows in the window even when count exceeds Task 2's default `limit` of 50 (e.g., 60 entries in window → all 60 exported).
  - `?hours=6` exports entries from `[now - 6h, now]`; explicit `?since=...&until=...` exports entries in inclusive `[since, until]`; optional `&severity=critical` filters exported entries.
  - `?format=json` returns `200` with `application/json` matching `{"title": "Shift Handoff Briefing", "period": {"since": ..., "until": ...}, "count": N, "handoffs": [...]}` in chronological order.
  - Multiline summaries render with indented continuation lines in Markdown without breaking the bullet list.
  - Invalid parameters (`?format=csv`, `?hours=0`, `?hours=-1`, `?hours=24&since=...`, `since > until`, invalid ISO timestamp, invalid `severity`) return `400` with `ErrorResponse`.

- **`AC-HANDOFF-EXPORT-2` (Empty window returns valid empty briefing structure, not an error):**
  - Requesting Markdown export over a valid window with zero matching entries returns `200` (`text/markdown`), containing `# Shift Handoff Briefing`, the resolved `**Period:** ...`, `**Total handoffs:** 0`, and `No handoffs recorded in this period.`.
  - Requesting JSON export (`?format=json`) over an empty window returns `200` (`application/json`) with `title == "Shift Handoff Briefing"`, valid `period.since`/`period.until`, `count == 0`, and `handoffs == []`.

### Operational & Resilience Criteria

- **Health check:** `GET /health` returns `200 {"status": "ok"}` when SQLite is accessible, and `503` with `ErrorResponse` when the database cannot be accessed.
- **Storage error handling:** Simulating `sqlite3.OperationalError` (e.g., locked/unwritable DB) on create/list/export returns `503` with `error == "storage_unavailable"` and no traceback leaked.
