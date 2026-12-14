from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from shift_handoff.errors import StorageError
from shift_handoff.schemas import HandoffRecord, Severity

_SCHEMA_SQL = """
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
"""


class HandoffRepository:
    def __init__(self, db_path: Path, busy_timeout_ms: int = 5000) -> None:
        self.db_path = db_path
        self.busy_timeout_ms = busy_timeout_ms

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout={int(self.busy_timeout_ms)};")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
            raise StorageError() from exc
        except Exception:
            if conn is not None:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
            raise
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def initialize(self) -> None:
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError() from exc

        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.executescript(_SCHEMA_SQL)

    def check_health(self) -> None:
        with self._connect() as conn:
            conn.execute("SELECT 1;").fetchone()

    def insert(self, record: HandoffRecord) -> HandoffRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO handoffs (id, author_id, timestamp, severity, summary)
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.author_id,
                    record.timestamp,
                    record.severity,
                    record.summary,
                ),
            )
        return record

    def list_handoffs(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        severity: Severity | None = None,
        limit: int | None = None,
        ascending: bool = False,
    ) -> list[HandoffRecord]:
        clauses: list[str] = []
        params: list[Any] = []

        if since is not None:
            clauses.append("timestamp >= ?")
            params.append(since)
        if until is not None:
            clauses.append("timestamp <= ?")
            params.append(until)
        if severity is not None:
            clauses.append("severity = ?")
            params.append(severity)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        direction = "ASC" if ascending else "DESC"
        limit_sql = ""
        if limit is not None:
            limit_sql = "LIMIT ?"
            params.append(limit)

        query = f"""
            SELECT id, author_id, timestamp, severity, summary
            FROM handoffs
            {where_sql}
            ORDER BY timestamp {direction}, seq {direction}
            {limit_sql};
        """

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            HandoffRecord(
                id=row["id"],
                author_id=row["author_id"],
                timestamp=row["timestamp"],
                severity=row["severity"],
                summary=row["summary"],
            )
            for row in rows
        ]
