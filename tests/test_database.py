from stitch_sewing_tracking_inventory_and_clothing_hub.database import Database, SCHEMA_VERSION


def test_database_migrates_and_enforces_foreign_keys():
    database = Database()
    try:
        with database.read() as connection:
            assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
        assert {"customers", "garments", "inventory_items", "work_orders", "audit_events"} <= tables
        assert database.health()
    finally:
        database.close()
