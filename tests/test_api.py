from __future__ import annotations

import io
import json

import pytest

from stitch_sewing_tracking_inventory_and_clothing_hub.api import create_app
from stitch_sewing_tracking_inventory_and_clothing_hub.service import ProjectService


def invoke(app, path="/health", method="GET", payload=None, *, token="test-secret", query="", raw_body=None):
    body = raw_body if raw_body is not None else (
        json.dumps(payload).encode("utf-8") if payload is not None else b""
    )
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "HTTP_AUTHORIZATION": f"Bearer {token}" if token else "",
        "wsgi.input": io.BytesIO(body),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = int(status.split()[0])
        captured["headers"] = dict(headers)

    response = b"".join(app(environ, start_response))
    captured["body"] = json.loads(response.decode("utf-8"))
    return captured


@pytest.fixture
def api():
    service = ProjectService()
    app = create_app(service, api_key="test-secret", max_request_bytes=2048)
    yield app
    service.close()


def test_health_is_public_and_reports_database(api):
    response = invoke(api)
    assert response["status"] == 200
    assert response["body"]["database"] == "ok"


def test_protected_api_requires_bearer_key(api):
    response = invoke(api, "/api/v1/dashboard", token="wrong")
    assert response["status"] == 401
    assert response["headers"]["Cache-Control"] == "no-store"


def test_api_creates_customer_and_lists_it(api):
    created = invoke(api, "/api/v1/customers", "POST", {"full_name": "Asha"})
    assert created["status"] == 201
    listed = invoke(api, "/api/v1/customers")
    assert listed["body"]["items"][0]["full_name"] == "Asha"


def test_api_work_order_and_inventory_flow(api):
    customer = invoke(api, "/api/v1/customers", "POST", {"full_name": "Asha"})["body"]
    item = invoke(api, "/api/v1/inventory/items", "POST", {
        "sku": "FAB-API", "name": "Cotton", "unit": "metre", "quantity": 2,
    })["body"]
    order = invoke(api, "/api/v1/work-orders", "POST", {
        "customer_id": customer["id"], "title": "Stitch blouse",
    })["body"]
    consumed = invoke(api, f"/api/v1/work-orders/{order['id']}/materials", "POST", {
        "inventory_item_id": item["id"], "quantity": 0.5,
    })
    assert consumed["status"] == 200
    assert consumed["body"]["materials"][0]["quantity"] == 0.5


def test_api_rejects_malformed_json_and_large_body(api):
    malformed = invoke(api, "/api/v1/customers", "POST", raw_body=b"{bad")
    assert malformed["status"] == 400
    large = invoke(api, "/api/v1/customers", "POST", raw_body=b" " * 2050)
    assert large["status"] == 400


def test_api_validation_error_and_not_found(api):
    invalid = invoke(api, "/api/v1/customers", "POST", {"full_name": " "})
    missing = invoke(api, "/api/v1/not-a-route")
    assert invalid["status"] == 400
    assert missing["status"] == 404


def test_api_fails_closed_when_key_is_not_configured():
    service = ProjectService()
    app = create_app(service, api_key=None)
    response = invoke(app, "/api/v1/dashboard")
    assert response["status"] == 503
    service.close()
