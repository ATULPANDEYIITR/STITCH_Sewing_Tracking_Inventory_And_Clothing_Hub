"""measurement_profiles module for STITCH_Sewing_Tracking_Inventory_And_Clothing_Hub.

Project purpose: Enables households and independent tailors to record clothing measurements, alteration requests, fabric usage and garment repair history.

This module is an extension point for the domain capability represented by
its filename. Keep business rules here and expose stable functions to the
service layer. Validate inputs at module boundaries.
"""
from __future__ import annotations

def validate_payload(payload: dict) -> dict:
    """Return a defensive copy of a non-empty mapping."""
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)

def health_check() -> dict:
    """Return a minimal status response."""
    return {"module": "measurement_profiles", "status": "ok"}
