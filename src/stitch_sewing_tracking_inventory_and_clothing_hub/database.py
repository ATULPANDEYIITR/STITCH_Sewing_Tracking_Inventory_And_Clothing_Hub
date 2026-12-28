"""SQLite persistence, schema migration, and serialized transactions."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from collections.abc import Iterator
from pathlib import Path

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL CHECK(length(trim(full_name)) BETWEEN 1 AND 120),
    phone TEXT,
    email TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(full_name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS garments (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 120),
    garment_type TEXT NOT NULL CHECK(length(trim(garment_type)) BETWEEN 1 AND 80),
    fabric_description TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','ARCHIVED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_garments_customer ON garments(customer_id, created_at DESC);
CREATE TABLE IF NOT EXISTS measurement_profiles (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    label TEXT NOT NULL,
    unit TEXT NOT NULL CHECK(unit IN ('cm','in')),
    measurements_json TEXT NOT NULL,
    notes TEXT,
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_measurements_customer ON measurement_profiles(customer_id, recorded_at DESC);
CREATE TABLE IF NOT EXISTS inventory_items (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    unit TEXT NOT NULL CHECK(unit IN ('metre','yard','piece','roll','kg')),
    quantity REAL NOT NULL DEFAULT 0 CHECK(quantity >= 0),
    reorder_level REAL NOT NULL DEFAULT 0 CHECK(reorder_level >= 0),
    unit_cost_cents INTEGER NOT NULL DEFAULT 0 CHECK(unit_cost_cents >= 0),
    version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_reorder ON inventory_items(quantity, reorder_level);
CREATE TABLE IF NOT EXISTS work_orders (
    id TEXT PRIMARY KEY,
    order_number TEXT NOT NULL UNIQUE,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    garment_id TEXT REFERENCES garments(id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL CHECK(status IN ('DRAFT','CONFIRMED','IN_PROGRESS','READY','DELIVERED','CANCELLED')),
    due_date TEXT,
    quoted_amount_cents INTEGER NOT NULL DEFAULT 0 CHECK(quoted_amount_cents >= 0),
    currency TEXT NOT NULL DEFAULT 'INR' CHECK(length(currency) = 3),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_work_orders_status_due ON work_orders(status, due_date);
CREATE INDEX IF NOT EXISTS idx_work_orders_customer ON work_orders(customer_id, created_at DESC);
CREATE TABLE IF NOT EXISTS work_order_events (
    id TEXT PRIMARY KEY,
    work_order_id TEXT NOT NULL REFERENCES work_orders(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    notes TEXT,
    actor TEXT NOT NULL,
    changed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_work_order_events_order ON work_order_events(work_order_id, changed_at);
CREATE TABLE IF NOT EXISTS work_order_materials (
    id TEXT PRIMARY KEY,
    work_order_id TEXT NOT NULL REFERENCES work_orders(id) ON DELETE RESTRICT,
    inventory_item_id TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE RESTRICT,
    quantity REAL NOT NULL CHECK(quantity > 0),
    unit TEXT NOT NULL,
    unit_cost_cents INTEGER NOT NULL CHECK(unit_cost_cents >= 0),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_work_order_materials_order ON work_order_materials(work_order_id);
CREATE TABLE IF NOT EXISTS stock_movements (
    id TEXT PRIMARY KEY,
    inventory_item_id TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE RESTRICT,
    work_order_id TEXT REFERENCES work_orders(id) ON DELETE RESTRICT,
    movement_type TEXT NOT NULL CHECK(movement_type IN ('RECEIPT','ISSUE')),
    quantity_delta REAL NOT NULL CHECK(quantity_delta <> 0),
    quantity_after REAL NOT NULL CHECK(quantity_after >= 0),
    reason TEXT NOT NULL,
    reference_id TEXT,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stock_movements_item ON stock_movements(inventory_item_id, created_at DESC);
CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    event_data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_type, entity_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
CREATE TABLE IF NOT EXISTS generic_records (
    id TEXT PRIMARY KEY,
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Database:
    """A small SQLite unit-of-work with explicit, thread-safe transactions."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(Path(path).expanduser()) if str(path) != ":memory:" else ":memory:"
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(
            self.path, check_same_thread=False, isolation_level=None, timeout=10.0
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        if self.path != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._connection.execute("PRAGMA synchronous = NORMAL")
        self.migrate()

    def migrate(self) -> None:
        """Apply the initial schema and record its version atomically."""
        with self._lock:
            current = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
            if current > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {current} is newer than supported {SCHEMA_VERSION}"
                )
            if current < 1:
                self._connection.executescript(_SCHEMA)
                self._connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a write unit atomically; inventory updates use BEGIN IMMEDIATE."""
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except Exception:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Serialize access to the shared SQLite connection."""
        with self._lock:
            yield self._connection

    def health(self) -> bool:
        with self.read() as connection:
            row = connection.execute("PRAGMA quick_check").fetchone()
            return bool(row and row[0] == "ok")

    def close(self) -> None:
        with self._lock:
            self._connection.close()
