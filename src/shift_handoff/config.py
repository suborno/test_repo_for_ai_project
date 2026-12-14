from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB_PATH = "./handoffs.db"
DEFAULT_SQLITE_BUSY_TIMEOUT_MS = 5000


@dataclass(frozen=True)
class Settings:
    db_path: Path
    sqlite_busy_timeout_ms: int = DEFAULT_SQLITE_BUSY_TIMEOUT_MS


def load_settings() -> Settings:
    raw_path = os.environ.get("HANDOFF_DB_PATH", DEFAULT_DB_PATH)
    return Settings(db_path=Path(raw_path))
