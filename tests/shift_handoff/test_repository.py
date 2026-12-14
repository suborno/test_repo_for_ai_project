from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from shift_handoff.errors import StorageError
from shift_handoff.repository import HandoffRepository
from shift_handoff.schemas import HandoffRecord


def test_initialize_creates_parent_dir_wal_mode_and_indexes(tmp_path: Path) -> None:
    nested_db = tmp_path / "deep" / "nested" / "handoffs.db"
    repo = HandoffRepository(db_path=nested_db)
    repo.initialize()
    repo.check_health()

    assert nested_db.exists()
    with sqlite3.connect(nested_db) as conn:
        (journal_mode,) = conn.execute("PRAGMA journal_mode;").fetchone()
        assert journal_mode.lower() == "wal"

        indexes = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='handoffs';"
            ).fetchall()
        }
        assert "idx_handoffs_timestamp_seq" in indexes
        assert "idx_handoffs_severity_timestamp" in indexes


def test_insert_and_list_ordering_with_seq_tiebreaker(
    repository: HandoffRepository,
) -> None:
    same_ts = "2026-12-14T10:00:00.000000Z"
    later_ts = "2026-12-14T11:00:00.000000Z"

    first = HandoffRecord(
        id=str(uuid4()),
        author_id="alice",
        timestamp=same_ts,
        severity="info",
        summary="First at 10:00",
    )
    second = HandoffRecord(
        id=str(uuid4()),
        author_id="bob",
        timestamp=same_ts,
        severity="warning",
        summary="Second at 10:00",
    )
    third = HandoffRecord(
        id=str(uuid4()),
        author_id="carol",
        timestamp=later_ts,
        severity="critical",
        summary="Later at 11:00",
    )

    repository.insert(first)
    repository.insert(second)
    repository.insert(third)

    desc_rows = repository.list_handoffs(ascending=False)
    assert [r.id for r in desc_rows] == [third.id, second.id, first.id]

    asc_rows = repository.list_handoffs(ascending=True)
    assert [r.id for r in asc_rows] == [first.id, second.id, third.id]


def test_list_inclusive_time_and_severity_filters_and_limit(
    repository: HandoffRepository,
) -> None:
    entries = [
        HandoffRecord(
            id=str(uuid4()),
            author_id="a",
            timestamp="2026-12-14T08:00:00.000000Z",
            severity="info",
            summary="t1",
        ),
        HandoffRecord(
            id=str(uuid4()),
            author_id="b",
            timestamp="2026-12-14T09:00:00.000000Z",
            severity="warning",
            summary="t2",
        ),
        HandoffRecord(
            id=str(uuid4()),
            author_id="c",
            timestamp="2026-12-14T10:00:00.000000Z",
            severity="warning",
            summary="t3",
        ),
    ]
    for item in entries:
        repository.insert(item)

    filtered = repository.list_handoffs(
        since="2026-12-14T08:00:00.000000Z",
        until="2026-12-14T09:00:00.000000Z",
    )
    assert [r.summary for r in filtered] == ["t2", "t1"]

    warnings_limited = repository.list_handoffs(severity="warning", limit=1)
    assert [r.summary for r in warnings_limited] == ["t3"]


def test_sqlite_operational_error_raises_storage_error_and_rolls_back(
    repository: HandoffRepository,
    count_rows: Callable[[], int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    duplicate_id = str(uuid4())
    record = HandoffRecord(
        id=duplicate_id,
        author_id="alice",
        timestamp="2026-12-14T10:30:00.000000Z",
        severity="info",
        summary="Initial record",
    )
    repository.insert(record)
    assert count_rows() == 1

    with pytest.raises(StorageError) as exc_info:
        repository.insert(record)
    assert "INSERT" not in str(exc_info.value)
    assert count_rows() == 1

    def _broken_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sqlite3, "connect", _broken_connect)
    with pytest.raises(StorageError):
        repository.list_handoffs()
