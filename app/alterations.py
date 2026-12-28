"""Compatibility facade for alteration pricing and work-order services."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def create_alteration_order(service: ProjectService, customer_id: str, title: str, **kwargs: Any) -> dict[str, Any]:
    return service.create_work_order(customer_id, title, **kwargs)


def estimate_alteration(service: ProjectService, labor_amount: Any, material_amount: Any = 0,
                        **kwargs: Any) -> dict[str, str]:
    return service.estimate_alteration(labor_amount, material_amount, **kwargs)


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "alterations", "status": "ok", "implementation": "ProjectService"}
