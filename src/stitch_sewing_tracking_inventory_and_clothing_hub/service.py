"""Application services for customer, garment, stock, and work-order workflows."""
from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import uuid4
from typing import Any

from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError
from .models import (
    INVENTORY_UNITS,
    MEASUREMENT_FIELDS,
    MEASUREMENT_UNITS,
    WORK_ORDER_STATUSES,
    WORK_ORDER_TRANSITIONS,
    ProjectRecord,
)

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: Any, field: str, *, maximum: int = 160, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    result = value.strip()
    if not result and optional:
        return None
    if not result or len(result) > maximum:
        raise ValidationError(f"{field} must contain 1 to {maximum} characters")
    return result


def _number(value: Any, field: str, *, minimum: float = 0.0, allow_zero: bool = True) -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a number") from exc
    if not math.isfinite(number) or number < minimum or (not allow_zero and number == 0):
        qualifier = "greater than zero" if not allow_zero else f"at least {minimum}"
        raise ValidationError(f"{field} must be {qualifier}")
    if round(number, 3) != number:
        raise ValidationError(f"{field} supports at most 3 decimal places")
    return number


def _money_cents(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a non-negative amount")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"{field} must be a non-negative amount") from exc
    if not amount.is_finite() or amount < 0:
        raise ValidationError(f"{field} must be a non-negative amount")
    return int((amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100))


def _money_value(cents: int) -> str:
    return f"{Decimal(cents) / Decimal(100):.2f}"


def _actor(value: Any) -> str:
    return _text(value, "actor", maximum=100) or "system"


def _row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class ProjectService:
    """Business service backed by SQLite; the default database is in-memory.

    Passing a filesystem path makes records durable across process restarts.
    The generic \`\`create/get/list\`\` methods remain for compatibility with the
    original scaffold while domain-specific methods provide validated flows.
    """

    def __init__(self, database_path: str = ":memory:", database: Database | None = None) -> None:
        self.database = database or Database(database_path)

    def close(self) -> None:
        self.database.close()

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *, actor: str, action: str, entity_type: str, entity_id: str,
        event_data: dict[str, Any] | None = None,
    ) -> None:
        connection.execute(
            "INSERT INTO audit_events(id,actor,action,entity_type,entity_id,event_data_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (str(uuid4()), actor, action, entity_type, entity_id,
             json.dumps(event_data or {}, sort_keys=True, separators=(",", ":")), _now()),
        )

    @staticmethod
    def _require_exists(connection: sqlite3.Connection, table: str, record_id: str) -> sqlite3.Row:
        # Table names are selected only by internal callers, never user input.
        row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"{table.rstrip('s').replace('_', ' ')} not found")
        return row

    # Backward-compatible generic record service.
    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = ProjectRecord(data=dict(payload) if isinstance(payload, dict) else payload)
        if {"id", "created_at"}.intersection(record.data):
            raise ValidationError("payload cannot override reserved record fields")
        try:
            encoded = json.dumps(record.data, allow_nan=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValidationError("payload must contain JSON-compatible values") from exc
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO generic_records(id,data_json,created_at) VALUES(?,?,?)",
                (record.id, encoded, record.created_at),
            )
            self._audit(connection, actor="system", action="create", entity_type="generic_record",
                        entity_id=record.id)
        return {"id": record.id, **record.data}

    def get(self, record_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM generic_records WHERE id=?", (record_id,)).fetchone()
        if row is None:
            raise KeyError(f"Record not found: {record_id}")
        return {"id": row["id"], **json.loads(row["data_json"])}

    def list(self) -> list[dict[str, Any]]:
        with self.database.read() as connection:
            rows = connection.execute("SELECT * FROM generic_records ORDER BY created_at DESC").fetchall()
        return [{"id": row["id"], **json.loads(row["data_json"])} for row in rows]

    # Customer and garment management.
    def create_customer(
        self, full_name: str, phone: str | None = None, email: str | None = None,
        *, actor: str = "system",
    ) -> dict[str, Any]:
        name = _text(full_name, "full_name", maximum=120)
        clean_phone = _text(phone, "phone", maximum=32, optional=True)
        clean_email = _text(email, "email", maximum=254, optional=True)
        if clean_email and not _EMAIL_RE.fullmatch(clean_email):
            raise ValidationError("email must be a valid email address")
        now, customer_id, who = _now(), str(uuid4()), _actor(actor)
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO customers(id,full_name,phone,email,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                (customer_id, name, clean_phone, clean_email, now, now),
            )
            self._audit(connection, actor=who, action="customer.created", entity_type="customer",
                        entity_id=customer_id, event_data={"full_name": name})
        return self.get_customer(customer_id)

    def get_customer(self, customer_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
        if row is None:
            raise NotFoundError("customer not found")
        return dict(row)

    def list_customers(self, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            rows = connection.execute(
                "SELECT * FROM customers ORDER BY full_name COLLATE NOCASE LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def create_garment(
        self, customer_id: str, name: str, garment_type: str,
        fabric_description: str | None = None, *, actor: str = "system",
    ) -> dict[str, Any]:
        clean_name = _text(name, "name", maximum=120)
        clean_type = _text(garment_type, "garment_type", maximum=80)
        fabric = _text(fabric_description, "fabric_description", maximum=250, optional=True)
        now, garment_id, who = _now(), str(uuid4()), _actor(actor)
        with self.database.transaction() as connection:
            self._require_exists(connection, "customers", customer_id)
            connection.execute(
                "INSERT INTO garments(id,customer_id,name,garment_type,fabric_description,status,created_at,updated_at) VALUES(?,?,?,?,?,'ACTIVE',?,?)",
                (garment_id, customer_id, clean_name, clean_type, fabric, now, now),
            )
            self._audit(connection, actor=who, action="garment.created", entity_type="garment",
                        entity_id=garment_id, event_data={"customer_id": customer_id})
        return self.get_garment(garment_id)

    def get_garment(self, garment_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM garments WHERE id=?", (garment_id,)).fetchone()
        if row is None:
            raise NotFoundError("garment not found")
        return dict(row)

    def list_garments(self, *, customer_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            if customer_id:
                rows = connection.execute(
                    "SELECT * FROM garments WHERE customer_id=? ORDER BY created_at DESC LIMIT ?",
                    (customer_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM garments ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(row) for row in rows]

    # Immutable measurement history.
    def record_measurements(
        self, customer_id: str, measurements: dict[str, Any], *, unit: str = "cm",
        label: str = "Default", notes: str | None = None, actor: str = "system",
    ) -> dict[str, Any]:
        if unit not in MEASUREMENT_UNITS:
            raise ValidationError("unit must be 'cm' or 'in'")
        if not isinstance(measurements, dict) or not measurements:
            raise ValidationError("measurements must be a non-empty object")
        if any(not isinstance(key, str) for key in measurements):
            raise ValidationError("measurement names must be strings")
        unknown = sorted(set(measurements) - MEASUREMENT_FIELDS)
        if unknown:
            raise ValidationError(f"unsupported measurement fields: {', '.join(unknown)}")
        clean: dict[str, float] = {}
        for key, value in measurements.items():
            clean[key] = _number(value, f"measurements.{key}", minimum=0, allow_zero=False)
        clean_label = _text(label, "label", maximum=80)
        clean_notes = _text(notes, "notes", maximum=500, optional=True)
        profile_id, now, who = str(uuid4()), _now(), _actor(actor)
        with self.database.transaction() as connection:
            self._require_exists(connection, "customers", customer_id)
            connection.execute(
                "INSERT INTO measurement_profiles(id,customer_id,label,unit,measurements_json,notes,recorded_at) VALUES(?,?,?,?,?,?,?)",
                (profile_id, customer_id, clean_label, unit, json.dumps(clean, sort_keys=True), clean_notes, now),
            )
            self._audit(connection, actor=who, action="measurements.recorded", entity_type="measurement_profile",
                        entity_id=profile_id, event_data={"customer_id": customer_id, "unit": unit})
        return self.get_measurement_profile(profile_id)

    def get_measurement_profile(self, profile_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM measurement_profiles WHERE id=?", (profile_id,)).fetchone()
        if row is None:
            raise NotFoundError("measurement profile not found")
        result = dict(row)
        result["measurements"] = json.loads(result.pop("measurements_json"))
        return result

    def list_measurements(self, customer_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            rows = connection.execute(
                "SELECT * FROM measurement_profiles WHERE customer_id=? ORDER BY recorded_at DESC,rowid DESC LIMIT ?",
                (customer_id, limit),
            ).fetchall()
        return [
            {**{key: value for key, value in dict(row).items() if key != "measurements_json"},
             "measurements": json.loads(row["measurements_json"])} for row in rows
        ]

    # Fabric and notions inventory with an auditable stock ledger.
    def create_inventory_item(
        self, sku: str, name: str, unit: str, *, quantity: Any = 0,
        reorder_level: Any = 0, unit_cost: Any = 0, actor: str = "system",
    ) -> dict[str, Any]:
        clean_sku = _text(sku, "sku", maximum=48)
        clean_name = _text(name, "name", maximum=120)
        if unit not in INVENTORY_UNITS:
            raise ValidationError(f"unit must be one of: {', '.join(sorted(INVENTORY_UNITS))}")
        opening = _number(quantity, "quantity")
        reorder = _number(reorder_level, "reorder_level")
        cents, item_id, now, who = _money_cents(unit_cost, "unit_cost"), str(uuid4()), _now(), _actor(actor)
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO inventory_items(id,sku,name,unit,quantity,reorder_level,unit_cost_cents,version,created_at,updated_at) VALUES(?,?,?,?,?,?,?,0,?,?)",
                (item_id, clean_sku, clean_name, unit, opening, reorder, cents, now, now),
            )
            if opening > 0:
                connection.execute(
                    "INSERT INTO stock_movements(id,inventory_item_id,movement_type,quantity_delta,quantity_after,reason,actor,created_at) VALUES(?,?,'RECEIPT',?,?,?, ?,?)",
                    (str(uuid4()), item_id, opening, opening, "opening balance", who, now),
                )
            self._audit(connection, actor=who, action="inventory_item.created", entity_type="inventory_item",
                        entity_id=item_id, event_data={"sku": clean_sku, "opening_quantity": opening})
        return self.get_inventory_item(item_id)

    def get_inventory_item(self, item_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM inventory_items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise NotFoundError("inventory item not found")
        return self._inventory_view(row)

    @staticmethod
    def _inventory_view(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["unit_cost"] = _money_value(result.pop("unit_cost_cents"))
        result["low_stock"] = result["quantity"] <= result["reorder_level"]
        return result

    def list_inventory(self, *, low_stock_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            sql = "SELECT * FROM inventory_items"
            if low_stock_only:
                sql += " WHERE quantity <= reorder_level"
            sql += " ORDER BY name COLLATE NOCASE LIMIT ?"
            rows = connection.execute(sql, (limit,)).fetchall()
        return [self._inventory_view(row) for row in rows]

    def adjust_inventory(
        self, item_id: str, quantity_delta: Any, reason: str, *,
        reference_id: str | None = None, actor: str = "system",
    ) -> dict[str, Any]:
        if isinstance(quantity_delta, bool):
            raise ValidationError("quantity_delta must be a non-zero number")
        try:
            signed_delta = float(quantity_delta)
        except (TypeError, ValueError) as exc:
            raise ValidationError("quantity_delta must be a non-zero number") from exc
        if not math.isfinite(signed_delta) or signed_delta == 0 or round(signed_delta, 3) != signed_delta:
            raise ValidationError("quantity_delta must be finite, non-zero, and have at most 3 decimal places")
        _number(abs(signed_delta), "quantity_delta", minimum=0, allow_zero=False)
        clean_reason, who = _text(reason, "reason", maximum=250), _actor(actor)
        clean_reference = _text(reference_id, "reference_id", maximum=120, optional=True)
        now = _now()
        with self.database.transaction() as connection:
            item = self._require_exists(connection, "inventory_items", item_id)
            after = round(float(item["quantity"]) + signed_delta, 3)
            if after < 0:
                raise ConflictError("insufficient inventory quantity")
            connection.execute(
                "UPDATE inventory_items SET quantity=?, version=version+1, updated_at=? WHERE id=?",
                (after, now, item_id),
            )
            connection.execute(
                "INSERT INTO stock_movements(id,inventory_item_id,movement_type,quantity_delta,quantity_after,reason,reference_id,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (str(uuid4()), item_id, "RECEIPT" if signed_delta > 0 else "ISSUE",
                 signed_delta, after, clean_reason, clean_reference, who, now),
            )
            self._audit(connection, actor=who, action="inventory.adjusted", entity_type="inventory_item",
                        entity_id=item_id, event_data={"quantity_delta": signed_delta, "quantity_after": after,
                                                       "reason": clean_reason})
        return self.get_inventory_item(item_id)

    def list_stock_movements(self, item_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            rows = connection.execute(
                "SELECT * FROM stock_movements WHERE inventory_item_id=? ORDER BY created_at DESC,rowid DESC LIMIT ?",
                (item_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    # Work-order management and strict state machine.
    def create_work_order(
        self, customer_id: str, title: str, *, garment_id: str | None = None,
        description: str | None = None, due_date: str | None = None,
        quoted_amount: Any = 0, currency: str = "INR", actor: str = "system",
    ) -> dict[str, Any]:
        clean_title = _text(title, "title", maximum=160)
        clean_description = _text(description, "description", maximum=1000, optional=True)
        clean_currency = _text(currency, "currency", maximum=3).upper()
        if not re.fullmatch(r"[A-Z]{3}", clean_currency):
            raise ValidationError("currency must be a three-letter ISO currency code")
        if due_date is not None:
            try:
                date.fromisoformat(due_date)
            except (TypeError, ValueError) as exc:
                raise ValidationError("due_date must use YYYY-MM-DD format") from exc
        cents, order_id, now, who = _money_cents(quoted_amount, "quoted_amount"), str(uuid4()), _now(), _actor(actor)
        order_number = f"ST-{datetime.now(timezone.utc):%Y%m%d}-{order_id[:8].upper()}"
        with self.database.transaction() as connection:
            self._require_exists(connection, "customers", customer_id)
            if garment_id:
                garment = self._require_exists(connection, "garments", garment_id)
                if garment["customer_id"] != customer_id:
                    raise ValidationError("garment must belong to the selected customer")
            connection.execute(
                "INSERT INTO work_orders(id,order_number,customer_id,garment_id,title,description,status,due_date,quoted_amount_cents,currency,created_at,updated_at) VALUES(?,?,?,?,?,?,'DRAFT',?,?,?,?,?)",
                (order_id, order_number, customer_id, garment_id, clean_title, clean_description,
                 due_date, cents, clean_currency, now, now),
            )
            connection.execute(
                "INSERT INTO work_order_events(id,work_order_id,from_status,to_status,notes,actor,changed_at) VALUES(?,?,NULL,'DRAFT','Order created',?,?)",
                (str(uuid4()), order_id, who, now),
            )
            self._audit(connection, actor=who, action="work_order.created", entity_type="work_order",
                        entity_id=order_id, event_data={"order_number": order_number})
        return self.get_work_order(order_id)

    def get_work_order(self, order_id: str) -> dict[str, Any]:
        with self.database.read() as connection:
            row = connection.execute("SELECT * FROM work_orders WHERE id=?", (order_id,)).fetchone()
            if row is None:
                raise NotFoundError("work order not found")
            events = connection.execute(
                "SELECT from_status,to_status,notes,actor,changed_at FROM work_order_events WHERE work_order_id=? ORDER BY changed_at,rowid",
                (order_id,),
            ).fetchall()
            materials = connection.execute(
                "SELECT wom.id,wom.inventory_item_id,ii.sku,ii.name,wom.quantity,wom.unit,wom.unit_cost_cents,wom.created_at FROM work_order_materials wom JOIN inventory_items ii ON ii.id=wom.inventory_item_id WHERE wom.work_order_id=? ORDER BY wom.created_at,wom.rowid",
                (order_id,),
            ).fetchall()
        result = dict(row)
        result["quoted_amount"] = _money_value(result.pop("quoted_amount_cents"))
        result["events"] = [dict(event) for event in events]
        result["materials"] = [
            {**{key: value for key, value in dict(material).items() if key != "unit_cost_cents"},
             "unit_cost": _money_value(material["unit_cost_cents"])} for material in materials
        ]
        return result

    def list_work_orders(self, *, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        if status is not None and status not in WORK_ORDER_STATUSES:
            raise ValidationError("status is not a recognized work-order status")
        with self.database.read() as connection:
            if status:
                rows = connection.execute(
                    "SELECT * FROM work_orders WHERE status=? ORDER BY created_at DESC LIMIT ?", (status, limit)
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM work_orders ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["quoted_amount"] = _money_value(item.pop("quoted_amount_cents"))
            result.append(item)
        return result

    def transition_work_order(
        self, order_id: str, new_status: str, *, notes: str | None = None, actor: str = "system",
    ) -> dict[str, Any]:
        target = _text(new_status, "new_status", maximum=24).upper()
        clean_notes, who, now = _text(notes, "notes", maximum=500, optional=True), _actor(actor), _now()
        if target not in WORK_ORDER_STATUSES:
            raise ValidationError("new_status is not a recognized work-order status")
        with self.database.transaction() as connection:
            order = self._require_exists(connection, "work_orders", order_id)
            current = order["status"]
            if target not in WORK_ORDER_TRANSITIONS[current]:
                raise ConflictError(f"cannot move work order from {current} to {target}")
            connection.execute(
                "UPDATE work_orders SET status=?,updated_at=? WHERE id=?", (target, now, order_id)
            )
            connection.execute(
                "INSERT INTO work_order_events(id,work_order_id,from_status,to_status,notes,actor,changed_at) VALUES(?,?,?,?,?,?,?)",
                (str(uuid4()), order_id, current, target, clean_notes, who, now),
            )
            self._audit(connection, actor=who, action="work_order.status_changed", entity_type="work_order",
                        entity_id=order_id, event_data={"from": current, "to": target})
        return self.get_work_order(order_id)

    def consume_material(
        self, order_id: str, item_id: str, quantity: Any, *, actor: str = "system",
    ) -> dict[str, Any]:
        amount, who, now = _number(quantity, "quantity", minimum=0, allow_zero=False), _actor(actor), _now()
        material_id = str(uuid4())
        with self.database.transaction() as connection:
            order = self._require_exists(connection, "work_orders", order_id)
            if order["status"] in {"DELIVERED", "CANCELLED"}:
                raise ConflictError("materials cannot be issued to a closed work order")
            item = self._require_exists(connection, "inventory_items", item_id)
            after = round(float(item["quantity"]) - amount, 3)
            if after < 0:
                raise ConflictError("insufficient inventory quantity")
            connection.execute(
                "UPDATE inventory_items SET quantity=?,version=version+1,updated_at=? WHERE id=?",
                (after, now, item_id),
            )
            connection.execute(
                "INSERT INTO work_order_materials(id,work_order_id,inventory_item_id,quantity,unit,unit_cost_cents,created_at) VALUES(?,?,?,?,?,?,?)",
                (material_id, order_id, item_id, amount, item["unit"], item["unit_cost_cents"], now),
            )
            connection.execute(
                "INSERT INTO stock_movements(id,inventory_item_id,work_order_id,movement_type,quantity_delta,quantity_after,reason,reference_id,actor,created_at) VALUES(?,?,?,'ISSUE',?,?,?,?,?,?)",
                (str(uuid4()), item_id, order_id, -amount, after, "work order material consumption", order["order_number"], who, now),
            )
            self._audit(connection, actor=who, action="work_order.material_consumed", entity_type="work_order",
                        entity_id=order_id, event_data={"inventory_item_id": item_id, "quantity": amount})
        return self.get_work_order(order_id)

    def estimate_alteration(
        self, labor_amount: Any, material_amount: Any = 0, *,
        complexity_multiplier: Any = 1, urgency_multiplier: Any = 1, tax_rate: Any = 0,
        currency: str = "INR",
    ) -> dict[str, str]:
        labor = Decimal(_money_cents(labor_amount, "labor_amount")) / 100
        material = Decimal(_money_cents(material_amount, "material_amount")) / 100

        def multiplier(value: Any, name: str) -> Decimal:
            try:
                number = Decimal(str(value))
            except InvalidOperation as exc:
                raise ValidationError(f"{name} must be a positive number") from exc
            if not number.is_finite() or number <= 0 or number > 10:
                raise ValidationError(f"{name} must be greater than 0 and no more than 10")
            return number

        complexity = multiplier(complexity_multiplier, "complexity_multiplier")
        urgency = multiplier(urgency_multiplier, "urgency_multiplier")
        try:
            tax = Decimal(str(tax_rate))
        except InvalidOperation as exc:
            raise ValidationError("tax_rate must be between 0 and 1") from exc
        if not tax.is_finite() or tax < 0 or tax > 1:
            raise ValidationError("tax_rate must be between 0 and 1")
        subtotal = (labor * complexity * urgency + material).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        tax_amount = (subtotal * tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = subtotal + tax_amount
        code = _text(currency, "currency", maximum=3).upper()
        if not re.fullmatch(r"[A-Z]{3}", code):
            raise ValidationError("currency must be a three-letter ISO currency code")
        return {"currency": code, "labor": f"{labor:.2f}", "materials": f"{material:.2f}",
                "subtotal": f"{subtotal:.2f}", "tax": f"{tax_amount:.2f}", "total": f"{total:.2f}"}

    # Analytics and append-only audit reads.
    def dashboard(self) -> dict[str, Any]:
        today = date.today()
        soon = (today + timedelta(days=7)).isoformat()
        with self.database.read() as connection:
            customers = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            garments = connection.execute("SELECT COUNT(*) FROM garments WHERE status='ACTIVE'").fetchone()[0]
            items = connection.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0]
            low_stock = connection.execute(
                "SELECT COUNT(*) FROM inventory_items WHERE quantity <= reorder_level"
            ).fetchone()[0]
            status_rows = connection.execute(
                "SELECT status,COUNT(*) AS count FROM work_orders GROUP BY status"
            ).fetchall()
            delivered_cents = connection.execute(
                "SELECT COALESCE(SUM(quoted_amount_cents),0) FROM work_orders WHERE status='DELIVERED'"
            ).fetchone()[0]
            due_soon = connection.execute(
                "SELECT COUNT(*) FROM work_orders WHERE due_date BETWEEN ? AND ? AND status NOT IN ('DELIVERED','CANCELLED')",
                (today.isoformat(), soon),
            ).fetchone()[0]
            recent = connection.execute(
                "SELECT id,order_number,title,status,due_date,quoted_amount_cents,currency FROM work_orders ORDER BY created_at DESC LIMIT 5"
            ).fetchall()
        recent_orders = []
        for row in recent:
            item = dict(row)
            item["quoted_amount"] = _money_value(item.pop("quoted_amount_cents"))
            recent_orders.append(item)
        return {
            "generated_at": _now(),
            "customers": customers,
            "active_garments": garments,
            "inventory_items": items,
            "low_stock_items": low_stock,
            "work_orders_by_status": {row["status"]: row["count"] for row in status_rows},
            "delivered_order_value": _money_value(delivered_cents),
            "due_within_7_days": due_soon,
            "recent_orders": recent_orders,
        }

    def list_audit_events(self, *, entity_type: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = self._limit(limit)
        with self.database.read() as connection:
            if entity_type:
                rows = connection.execute(
                    "SELECT * FROM audit_events WHERE entity_type=? ORDER BY created_at DESC,rowid DESC LIMIT ?",
                    (entity_type, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM audit_events ORDER BY created_at DESC,rowid DESC LIMIT ?", (limit,)
                ).fetchall()
        return [
            {**{key: value for key, value in dict(row).items() if key != "event_data_json"},
             "event_data": json.loads(row["event_data_json"])} for row in rows
        ]

    @staticmethod
    def _limit(limit: int) -> int:
        if isinstance(limit, bool):
            raise ValidationError("limit must be an integer between 1 and 500")
        try:
            value = int(limit)
        except (TypeError, ValueError) as exc:
            raise ValidationError("limit must be an integer between 1 and 500") from exc
        if not 1 <= value <= 500:
            raise ValidationError("limit must be an integer between 1 and 500")
        return value
