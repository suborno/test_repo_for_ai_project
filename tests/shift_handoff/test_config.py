from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from shift_handoff.config import Settings, load_settings


def test_load_settings_default_db_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HANDOFF_DB_PATH", raising=False)
    settings = load_settings()

    assert settings == Settings(db_path=Path("./handoffs.db"), sqlite_busy_timeout_ms=5000)
    assert settings.db_path == Path("./handoffs.db")
    assert settings.sqlite_busy_timeout_ms == 5000


def test_load_settings_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    custom_path = tmp_path / "nested" / "custom.db"
    monkeypatch.setenv("HANDOFF_DB_PATH", str(custom_path))
    settings = load_settings()

    assert settings.db_path == custom_path
    assert settings.sqlite_busy_timeout_ms == 5000


def test_settings_is_immutable() -> None:
    settings = Settings(db_path=Path("./handoffs.db"))
    with pytest.raises(FrozenInstanceError):
        settings.sqlite_busy_timeout_ms = 1000  # type: ignore[misc]
