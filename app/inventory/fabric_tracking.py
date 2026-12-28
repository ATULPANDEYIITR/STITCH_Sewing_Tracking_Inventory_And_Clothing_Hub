"""Compatibility facade for fabric inventory and stock movement workflows."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def create_inventory_item(service: ProjectService, sku: str, name: str, unit: str, **kwargs: Any) -> dict[str, Any]:
    return service.create_inventory_item(sku, name, unit, **kwargs)


def adjust_inventory(service: ProjectService, item_id: str, quantity_delta: Any,
                     reason: str, **kwargs: Any) -> dict[str, Any]:
    return service.adjust_inventory(item_id, quantity_delta, reason, **kwargs)


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "fabric_tracking", "status": "ok", "implementation": "ProjectService"}
