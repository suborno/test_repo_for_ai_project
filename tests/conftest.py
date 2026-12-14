from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shift_handoff.config import Settings
from shift_handoff.main import create_app
from shift_handoff.repository import HandoffRepository
from shift_handoff.service import HandoffService


@pytest.fixture
def tmp_db_path(tmp_path: Path) -> Path:
    return tmp_path / "handoffs.db"


@pytest.fixture
def fixed_now() -> datetime:
    return datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def settings(tmp_db_path: Path) -> Settings:
    return Settings(db_path=tmp_db_path)


@pytest.fixture
def repository(settings: Settings) -> HandoffRepository:
    repo = HandoffRepository(
        db_path=settings.db_path,
        busy_timeout_ms=settings.sqlite_busy_timeout_ms,
    )
    repo.initialize()
    return repo


@pytest.fixture
def service(repository: HandoffRepository, fixed_now: datetime) -> HandoffService:
    return HandoffService(repository=repository, clock=lambda: fixed_now)


@pytest.fixture
def app(settings: Settings, fixed_now: datetime) -> FastAPI:
    return create_app(settings=settings, clock=lambda: fixed_now)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def make_handoff(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _make(
        *,
        author_id: str = "alice",
        severity: str = "info",
        summary: str = "Routine shift handoff summary",
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "author_id": author_id,
            "severity": severity,
            "summary": summary,
        }
        if timestamp is not None:
            payload["timestamp"] = timestamp
        response = client.post("/handoffs", json=payload)
        assert response.status_code == 201, response.text
        return dict(response.json())

    return _make


@pytest.fixture
def count_rows(tmp_db_path: Path) -> Callable[[], int]:
    def _count() -> int:
        if not tmp_db_path.exists():
            return 0
        with sqlite3.connect(tmp_db_path) as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='handoffs'"
            ).fetchone()
            if row is None:
                return 0
            (total,) = conn.execute("SELECT COUNT(*) FROM handoffs").fetchone()
            return int(total)

    return _count
