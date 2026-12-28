"""Pricing service adapter retained for existing app/ imports."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def estimate(service: ProjectService, labor_amount: Any, material_amount: Any = 0,
             **kwargs: Any) -> dict[str, str]:
    return service.estimate_alteration(labor_amount, material_amount, **kwargs)


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "alteration_estimates", "status": "ok", "implementation": "ProjectService"}
