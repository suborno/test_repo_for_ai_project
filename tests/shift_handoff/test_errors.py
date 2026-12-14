from __future__ import annotations

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shift_handoff.config import Settings
from shift_handoff.main import create_app


def test_request_validation_error_returns_400_validation_error_and_invalid_json(
    client: TestClient,
) -> None:
    bad_json_resp = client.post(
        "/handoffs",
        content="{not-valid-json",
        headers={"Content-Type": "application/json"},
    )
    assert bad_json_resp.status_code == 400
    bad_json_body = bad_json_resp.json()
    assert bad_json_body["error"] == "invalid_json"
    assert isinstance(bad_json_body["details"], list)

    missing_resp = client.post("/handoffs", json={"author_id": "alice"})
    assert missing_resp.status_code == 400
    missing_body = missing_resp.json()
    assert missing_body["error"] == "validation_error"
    fields = {d["field"] for d in missing_body["details"]}
    assert "severity" in fields
    assert "summary" in fields


def test_storage_error_on_create_list_export_health_returns_503_without_traceback(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _locked_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sqlite3, "connect", _locked_connect)

    for resp in (
        client.get("/health"),
        client.get("/handoffs"),
        client.get("/handoffs/export"),
        client.post(
            "/handoffs",
            json={"author_id": "alice", "severity": "info", "summary": "test"},
        ),
    ):
        assert resp.status_code == 503
        body = resp.json()
        assert body == {
            "error": "storage_unavailable",
            "message": "Storage backend is currently unavailable",
            "details": [],
        }
        assert "Traceback" not in resp.text
        assert "sqlite3" not in resp.text


def test_unknown_route_returns_404_and_unsupported_method_returns_405(
    client: TestClient,
) -> None:
    not_found = client.get("/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json() == {
        "error": "not_found",
        "message": "Resource not found",
        "details": [],
    }

    method_not_allowed = client.delete("/handoffs")
    assert method_not_allowed.status_code == 405
    assert method_not_allowed.json() == {
        "error": "method_not_allowed",
        "message": "Method not allowed",
        "details": [],
    }


def test_unhandled_exception_returns_500_internal_error_without_traceback(
    settings: Settings,
) -> None:
    custom_app: FastAPI = create_app(settings=settings)

    @custom_app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal stack failure")

    with TestClient(custom_app, raise_server_exceptions=False) as err_client:
        resp = err_client.get("/boom")

    assert resp.status_code == 500
    assert resp.json() == {
        "error": "internal_error",
        "message": "An unexpected internal error occurred",
        "details": [],
    }
    assert "secret internal stack failure" not in resp.text
    assert "Traceback" not in resp.text
