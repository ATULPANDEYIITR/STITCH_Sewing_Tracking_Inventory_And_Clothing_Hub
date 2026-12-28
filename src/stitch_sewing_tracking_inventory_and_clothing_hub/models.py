"""Core records and domain constants for STITCH."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

WORK_ORDER_STATUSES = frozenset(
    {"DRAFT", "CONFIRMED", "IN_PROGRESS", "READY", "DELIVERED", "CANCELLED"}
)
WORK_ORDER_TRANSITIONS = {
    "DRAFT": frozenset({"CONFIRMED", "CANCELLED"}),
    "CONFIRMED": frozenset({"IN_PROGRESS", "CANCELLED"}),
    "IN_PROGRESS": frozenset({"READY", "CANCELLED"}),
    "READY": frozenset({"DELIVERED"}),
    "DELIVERED": frozenset(),
    "CANCELLED": frozenset(),
}
INVENTORY_UNITS = frozenset({"metre", "yard", "piece", "roll", "kg"})
MEASUREMENT_UNITS = frozenset({"cm", "in"})
MEASUREMENT_FIELDS = frozenset(
    {"neck", "chest", "waist", "hip", "shoulder", "sleeve_length", "inseam", "length", "armhole", "wrist"}
)


@dataclass(frozen=True)
class ProjectRecord:
    """Backward-compatible generic record retained for existing callers."""

    data: dict[str, Any]
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        if not isinstance(self.data, dict) or not self.data:
            raise ValueError("data must be a non-empty dictionary")
        if any(not isinstance(key, str) for key in self.data):
            raise ValueError("record keys must be strings")
