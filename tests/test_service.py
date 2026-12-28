from __future__ import annotations

import pytest

from stitch_sewing_tracking_inventory_and_clothing_hub.errors import (
    ConflictError,
    NotFoundError,
    ValidationError,
)


def test_legacy_generic_record_api_remains_compatible(service):
    record = service.create({"name": "sample"})
    assert service.get(record["id"])["name"] == "sample"
    assert service.list()[0]["id"] == record["id"]


def test_generic_records_reject_reserved_and_non_json_values(service):
    with pytest.raises(ValidationError):
        service.create({"id": "caller-controlled"})
    with pytest.raises(ValidationError):
        service.create({"unsafe": object()})


def test_customer_and_garment_lifecycle(service):
    customer = service.create_customer("  Asha Sharma ", phone="9999999999", email="asha@example.com")
    garment = service.create_garment(customer["id"], "Blue kurta", "Kurta", "Cotton")
    assert customer["full_name"] == "Asha Sharma"
    assert service.get_garment(garment["id"])["customer_id"] == customer["id"]
    assert service.list_garments(customer_id=customer["id"])[0]["id"] == garment["id"]


def test_customer_validation_and_missing_customer(service):
    with pytest.raises(ValidationError):
        service.create_customer("   ")
    with pytest.raises(ValidationError):
        service.create_customer("Asha", email="not-an-email")
    with pytest.raises(NotFoundError):
        service.create_garment("missing", "Kurta", "Kurta")


def test_measurement_profiles_are_validated_and_append_only(service):
    customer = service.create_customer("Asha")
    first = service.record_measurements(customer["id"], {"chest": 92, "waist": 76})
    second = service.record_measurements(customer["id"], {"chest": 94}, label="Updated")
    assert first["measurements"] == {"chest": 92.0, "waist": 76.0}
    assert len(service.list_measurements(customer["id"])) == 2
    assert second["label"] == "Updated"


def test_measurements_reject_unknown_non_positive_and_unsupported_units(service):
    customer = service.create_customer("Asha")
    with pytest.raises(ValidationError):
        service.record_measurements(customer["id"], {"shoe_size": 7})
    with pytest.raises(ValidationError):
        service.record_measurements(customer["id"], {"waist": 0})
    with pytest.raises(ValidationError):
        service.record_measurements(customer["id"], {"waist": 76}, unit="m")


def test_inventory_ledger_and_low_stock_alerts(service):
    item = service.create_inventory_item(
        "FAB-001", "Cotton fabric", "metre", quantity=12.5, reorder_level=4, unit_cost=125.75
    )
    assert item["quantity"] == 12.5
    assert item["unit_cost"] == "125.75"
    receipt = service.adjust_inventory(item["id"], 2, "supplier receipt")
    assert receipt["quantity"] == 14.5
    issue = service.adjust_inventory(item["id"], -11, "shop usage")
    assert issue["quantity"] == 3.5
    assert issue["low_stock"] is True
    assert len(service.list_stock_movements(item["id"])) == 3
    assert service.list_inventory(low_stock_only=True)[0]["id"] == item["id"]


def test_inventory_prevents_negative_stock_and_invalid_movements(service):
    item = service.create_inventory_item("THR-1", "Thread", "piece", quantity=1)
    with pytest.raises(ConflictError):
        service.adjust_inventory(item["id"], -2, "too much")
    with pytest.raises(ValidationError):
        service.adjust_inventory(item["id"], 0, "zero")
    with pytest.raises(ValidationError):
        service.adjust_inventory(item["id"], "not-a-number", "bad input")
    assert service.get_inventory_item(item["id"])["quantity"] == 1


def test_work_order_state_machine_and_audit_history(service):
    customer = service.create_customer("Asha")
    order = service.create_work_order(customer["id"], "Alter kurta", quoted_amount="850.50")
    assert order["status"] == "DRAFT"
    order = service.transition_work_order(order["id"], "CONFIRMED", actor="tailor-1")
    order = service.transition_work_order(order["id"], "IN_PROGRESS", notes="Cutting started")
    order = service.transition_work_order(order["id"], "READY")
    order = service.transition_work_order(order["id"], "DELIVERED")
    assert order["status"] == "DELIVERED"
    assert len(order["events"]) == 5
    assert order["quoted_amount"] == "850.50"
    assert any(event["action"] == "work_order.status_changed" for event in service.list_audit_events())


def test_work_order_rejects_invalid_transitions(service):
    customer = service.create_customer("Asha")
    order = service.create_work_order(customer["id"], "New blouse")
    with pytest.raises(ConflictError):
        service.transition_work_order(order["id"], "DELIVERED")
    with pytest.raises(ValidationError):
        service.transition_work_order(order["id"], "UNKNOWN")


def test_work_order_garment_must_belong_to_customer(service):
    one = service.create_customer("One")
    two = service.create_customer("Two")
    garment = service.create_garment(one["id"], "Shirt", "Shirt")
    with pytest.raises(ValidationError):
        service.create_work_order(two["id"], "Alter shirt", garment_id=garment["id"])


def test_material_consumption_is_atomic_and_attached_to_order(service):
    customer = service.create_customer("Asha")
    order = service.create_work_order(customer["id"], "Stitch dress")
    item = service.create_inventory_item("FAB-2", "Linen", "metre", quantity=5)
    result = service.consume_material(order["id"], item["id"], 1.25)
    assert result["materials"][0]["quantity"] == 1.25
    assert service.get_inventory_item(item["id"])["quantity"] == 3.75
    movement = service.list_stock_movements(item["id"])[0]
    assert movement["work_order_id"] == order["id"]


def test_material_consumption_rejects_shortage_and_closed_orders(service):
    customer = service.create_customer("Asha")
    order = service.create_work_order(customer["id"], "Stitch dress")
    item = service.create_inventory_item("FAB-3", "Silk", "metre", quantity=0.5)
    with pytest.raises(ConflictError):
        service.consume_material(order["id"], item["id"], 1)
    service.transition_work_order(order["id"], "CANCELLED")
    with pytest.raises(ConflictError):
        service.consume_material(order["id"], item["id"], 0.1)
    assert service.get_inventory_item(item["id"])["quantity"] == 0.5


def test_alteration_estimate_calculation_and_validation(service):
    estimate = service.estimate_alteration(
        500, 100, complexity_multiplier=1.5, urgency_multiplier=2, tax_rate="0.18"
    )
    assert estimate["subtotal"] == "1600.00"
    assert estimate["tax"] == "288.00"
    assert estimate["total"] == "1888.00"
    with pytest.raises(ValidationError):
        service.estimate_alteration(500, tax_rate=1.2)


def test_dashboard_aggregates_operational_metrics(service):
    customer = service.create_customer("Asha")
    service.create_inventory_item("FAB-4", "Low stock cloth", "metre", quantity=1, reorder_level=2)
    service.create_work_order(customer["id"], "Urgent alteration", due_date="2099-01-01")
    dashboard = service.dashboard()
    assert dashboard["customers"] == 1
    assert dashboard["inventory_items"] == 1
    assert dashboard["low_stock_items"] == 1
    assert dashboard["work_orders_by_status"]["DRAFT"] == 1


def test_sqlite_persistence_survives_service_reopen(tmp_path):
    path = tmp_path / "stitch.sqlite3"
    first = __import__("stitch_sewing_tracking_inventory_and_clothing_hub").ProjectService(str(path))
    customer = first.create_customer("Persistent customer")
    first.close()
    second = __import__("stitch_sewing_tracking_inventory_and_clothing_hub").ProjectService(str(path))
    try:
        assert second.get_customer(customer["id"])["full_name"] == "Persistent customer"
        assert second.database.health()
    finally:
        second.close()
