from __future__ import annotations

import pytest

from stitch_sewing_tracking_inventory_and_clothing_hub import ProjectService


@pytest.fixture
def service():
    instance = ProjectService()
    yield instance
    instance.close()
