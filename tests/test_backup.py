from __future__ import annotations

import sqlite3

from scripts.backup_database import backup_database
from stitch_sewing_tracking_inventory_and_clothing_hub import ProjectService


def test_online_backup_produces_integrity_checked_copy(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup" / "copy.sqlite3"
    service = ProjectService(str(source))
    service.create_customer("Backup customer")
    service.close()
    result = backup_database(source, destination)
    assert result == destination.resolve()
    with sqlite3.connect(destination) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1
