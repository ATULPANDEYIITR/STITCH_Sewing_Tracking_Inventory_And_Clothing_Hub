"""Compatibility facade for live operational and garment lifecycle analytics."""
from __future__ import annotations

from typing import Any

from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def build_dashboard(service: ProjectService) -> dict[str, Any]:
    return service.dashboard()


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)


def health_check() -> dict[str, str]:
    return {"module": "garment_lifecycle", "status": "ok", "implementation": "ProjectService"}
