"""Compatibility facade for the packaged garment service."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def create_garment(service: ProjectService, customer_id: str, name: str, garment_type: str,
                   fabric_description: str | None = None, *, actor: str = "system") -> dict[str, Any]:
    return service.create_garment(customer_id, name, garment_type, fabric_description, actor=actor)


def list_garments(service: ProjectService, *, customer_id: str | None = None,
                  limit: int = 100) -> list[dict[str, Any]]:
    return service.list_garments(customer_id=customer_id, limit=limit)


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Retain the original defensive payload helper for older integrations."""
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "garments", "status": "ok", "implementation": "ProjectService"}
