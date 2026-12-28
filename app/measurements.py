"""Compatibility facade for immutable customer measurement profiles."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def record_measurements(service: ProjectService, customer_id: str,
                        measurements: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    return service.record_measurements(customer_id, measurements, **kwargs)


def list_measurements(service: ProjectService, customer_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
    return service.list_measurements(customer_id, limit=limit)


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "measurements", "status": "ok", "implementation": "ProjectService"}
