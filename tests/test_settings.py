from __future__ import annotations

import pytest

from stitch_sewing_tracking_inventory_and_clothing_hub.settings import Settings


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("STITCH_API_KEY", "secret")
    monkeypatch.setenv("STITCH_PORT", "8123")
    monkeypatch.setenv("STITCH_DATABASE_PATH", "./tmp/db.sqlite3")
    settings = Settings.from_env()
    assert settings.api_key == "secret"
    assert settings.port == 8123
    assert settings.database_path == "./tmp/db.sqlite3"


def test_settings_reject_invalid_port(monkeypatch):
    monkeypatch.setenv("STITCH_PORT", "70000")
    with pytest.raises(ValueError):
        Settings.from_env()
