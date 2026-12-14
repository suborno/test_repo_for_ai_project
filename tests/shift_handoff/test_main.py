from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from shift_handoff.config import Settings
from shift_handoff.main import create_app


def test_create_app_initializes_db_on_lifespan_startup(tmp_path: Path) -> None:
    db_file = tmp_path / "subdir" / "startup.db"
    assert not db_file.exists()

    app = create_app(settings=Settings(db_path=db_file))
    with TestClient(app) as test_client:
        resp = test_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    assert db_file.exists()


def test_handoffs_persist_across_app_restart(tmp_db_path: Path) -> None:
    first_app = create_app(settings=Settings(db_path=tmp_db_path))
    with TestClient(first_app) as client_one:
        create_resp = client_one.post(
            "/handoffs",
            json={
                "author_id": "alice",
                "severity": "critical",
                "summary": "Primary replica failover completed; verify read replicas.",
                "timestamp": "2026-12-14T09:15:00Z",
            },
        )
        assert create_resp.status_code == 201
        created = create_resp.json()

    second_app = create_app(settings=Settings(db_path=tmp_db_path))
    with TestClient(second_app) as client_two:
        assert client_two.get("/health").status_code == 200
        list_resp = client_two.get("/handoffs")
        assert list_resp.status_code == 200
        assert list_resp.json() == {
            "items": [created],
            "count": 1,
            "limit": 50,
        }
