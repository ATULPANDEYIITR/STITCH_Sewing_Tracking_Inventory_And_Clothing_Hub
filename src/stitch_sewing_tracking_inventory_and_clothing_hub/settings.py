"""Environment-backed runtime settings."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_path: str = "./data/stitch.sqlite3"
    api_key: str | None = None
    host: str = "127.0.0.1"
    port: int = 8000
    max_request_bytes: int = 65536

    @classmethod
    def from_env(cls) -> "Settings":
        raw_port = os.getenv("STITCH_PORT", "8000")
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ValueError("STITCH_PORT must be an integer") from exc
        if not 1 <= port <= 65535:
            raise ValueError("STITCH_PORT must be between 1 and 65535")
        return cls(
            database_path=os.getenv("STITCH_DATABASE_PATH", "./data/stitch.sqlite3"),
            api_key=os.getenv("STITCH_API_KEY") or None,
            host=os.getenv("STITCH_HOST", "127.0.0.1"),
            port=port,
        )
