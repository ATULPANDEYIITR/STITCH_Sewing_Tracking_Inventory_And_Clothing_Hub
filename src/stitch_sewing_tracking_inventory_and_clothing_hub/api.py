"""Versioned JSON WSGI API with fail-closed API-key authentication."""
from __future__ import annotations

import hmac
import json
import logging
import re
from collections.abc import Callable
from io import BytesIO
from typing import Any
from urllib.parse import parse_qs

from .errors import ConflictError, NotFoundError, ValidationError
from .service import ProjectService

LOGGER = logging.getLogger(__name__)
_ORDER_STATUS_PATH = re.compile(r"^/api/v1/work-orders/([0-9a-fA-F-]+)/status$")
_ORDER_MATERIAL_PATH = re.compile(r"^/api/v1/work-orders/([0-9a-fA-F-]+)/materials$")
_STOCK_MOVEMENT_PATH = re.compile(r"^/api/v1/inventory/items/([0-9a-fA-F-]+)/movements$")

OPENAPI_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "STITCH API", "version": "1.0.0"},
    "security": [{"BearerAuth": []}],
    "components": {"securitySchemes": {"BearerAuth": {"type": "http", "scheme": "bearer"}}},
    "paths": {
        "/health": {"get": {"security": [], "summary": "Database health check"}},
        "/api/v1/dashboard": {"get": {"summary": "Operational dashboard"}},
        "/api/v1/customers": {"get": {"summary": "List customers"}, "post": {"summary": "Create customer"}},
        "/api/v1/garments": {"get": {"summary": "List garments"}, "post": {"summary": "Create garment"}},
        "/api/v1/measurements": {"post": {"summary": "Append a measurement profile"}},
        "/api/v1/inventory/items": {"get": {"summary": "List inventory"}, "post": {"summary": "Create inventory item"}},
        "/api/v1/inventory/items/{item_id}/movements": {"post": {"summary": "Adjust stock"}},
        "/api/v1/work-orders": {"get": {"summary": "List work orders"}, "post": {"summary": "Create work order"}},
        "/api/v1/work-orders/{order_id}/status": {"post": {"summary": "Advance a work-order status"}},
        "/api/v1/work-orders/{order_id}/materials": {"post": {"summary": "Consume inventory for a work order"}},
        "/api/v1/audit-events": {"get": {"summary": "Read audit events"}},
        "/api/v1/quotes/alteration-estimate": {"post": {"summary": "Calculate an alteration estimate"}},
    },
}


class StitchApplication:
    """Minimal WSGI application that keeps the service/database alive per process."""

    def __init__(
        self, service: ProjectService, *, api_key: str | None, max_request_bytes: int = 65536,
    ) -> None:
        if max_request_bytes < 1024:
            raise ValueError("max_request_bytes must be at least 1024")
        self.service = service
        self.api_key = api_key
        self.max_request_bytes = max_request_bytes

    def __call__(self, environ: dict[str, Any], start_response: Callable[..., Any]) -> list[bytes]:
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = str(environ.get("PATH_INFO", "/"))
        try:
            if path == "/health" and method == "GET":
                healthy = self.service.database.health()
                return self._respond(start_response, 200 if healthy else 503,
                                     {"status": "ok" if healthy else "degraded",
                                      "database": "ok" if healthy else "error"})
            if path == "/health":
                return self._respond(start_response, 405, {"error": "method_not_allowed"})
            if not self.api_key:
                return self._respond(start_response, 503, {"error": "api_authentication_not_configured"})
            supplied = str(environ.get("HTTP_AUTHORIZATION", ""))
            expected = f"Bearer {self.api_key}"
            if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
                return self._respond(start_response, 401, {"error": "unauthorized"},
                                      headers=[("WWW-Authenticate", "Bearer")])
            if path == "/api/v1/openapi.json" and method == "GET":
                return self._respond(start_response, 200, OPENAPI_DOCUMENT)
            query = parse_qs(str(environ.get("QUERY_STRING", "")), keep_blank_values=False)
            actor = environ.get("HTTP_X_STITCH_ACTOR", "api")
            if not isinstance(actor, str) or not actor.strip():
                actor = "api"
            body = self._read_json(environ) if method in {"POST", "PUT", "PATCH"} else {}
            result, status = self._dispatch(method, path, query, body, actor)
            return self._respond(start_response, status, result)
        except ValidationError as exc:
            return self._respond(start_response, 400, {"error": "validation_error", "message": str(exc)})
        except NotFoundError as exc:
            return self._respond(start_response, 404, {"error": "not_found", "message": str(exc)})
        except KeyError as exc:
            return self._respond(start_response, 404, {"error": "not_found", "message": str(exc)})
        except ConflictError as exc:
            return self._respond(start_response, 409, {"error": "conflict", "message": str(exc)})
        except Exception:
            LOGGER.exception("Unhandled STITCH API error")
            return self._respond(start_response, 500, {"error": "internal_server_error"})

    def _read_json(self, environ: dict[str, Any]) -> dict[str, Any]:
        raw_length = environ.get("CONTENT_LENGTH") or "0"
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Content-Length must be a valid integer") from exc
        if length < 0 or length > self.max_request_bytes:
            raise ValidationError("request body exceeds the configured size limit")
        stream = environ.get("wsgi.input") or BytesIO()
        payload = stream.read(length) if length else b""
        if len(payload) != length:
            raise ValidationError("request body length does not match Content-Length")
        if not payload:
            return {}
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("request body must be valid UTF-8 JSON") from exc
        if not isinstance(value, dict):
            raise ValidationError("request body must be a JSON object")
        return value

    def _dispatch(
        self, method: str, path: str, query: dict[str, list[str]],
        body: dict[str, Any], actor: str,
    ) -> tuple[Any, int]:
        limit = self._query_int(query, "limit", 100)
        if path == "/api/v1/dashboard" and method == "GET":
            return self.service.dashboard(), 200
        if path == "/api/v1/customers":
            if method == "GET":
                return {"items": self.service.list_customers(limit=limit)}, 200
            if method == "POST":
                return self.service.create_customer(
                    body.get("full_name"), body.get("phone"), body.get("email"), actor=actor
                ), 201
        if path == "/api/v1/garments":
            if method == "GET":
                customer_id = self._query_value(query, "customer_id")
                return {"items": self.service.list_garments(customer_id=customer_id, limit=limit)}, 200
            if method == "POST":
                return self.service.create_garment(
                    body.get("customer_id"), body.get("name"), body.get("garment_type"),
                    body.get("fabric_description"), actor=actor,
                ), 201
        if path == "/api/v1/measurements" and method == "POST":
            return self.service.record_measurements(
                body.get("customer_id"), body.get("measurements"), unit=body.get("unit", "cm"),
                label=body.get("label", "Default"), notes=body.get("notes"), actor=actor,
            ), 201
        if path == "/api/v1/inventory/items":
            if method == "GET":
                low_only = self._query_value(query, "low_stock_only") == "true"
                return {"items": self.service.list_inventory(low_stock_only=low_only, limit=limit)}, 200
            if method == "POST":
                return self.service.create_inventory_item(
                    body.get("sku"), body.get("name"), body.get("unit"),
                    quantity=body.get("quantity", 0), reorder_level=body.get("reorder_level", 0),
                    unit_cost=body.get("unit_cost", 0), actor=actor,
                ), 201
        match = _STOCK_MOVEMENT_PATH.fullmatch(path)
        if match and method == "POST":
            return self.service.adjust_inventory(
                match.group(1), body.get("quantity_delta"), body.get("reason"),
                reference_id=body.get("reference_id"), actor=actor,
            ), 200
        if path == "/api/v1/work-orders":
            if method == "GET":
                return {"items": self.service.list_work_orders(
                    status=self._query_value(query, "status"), limit=limit
                )}, 200
            if method == "POST":
                return self.service.create_work_order(
                    body.get("customer_id"), body.get("title"), garment_id=body.get("garment_id"),
                    description=body.get("description"), due_date=body.get("due_date"),
                    quoted_amount=body.get("quoted_amount", 0), currency=body.get("currency", "INR"),
                    actor=actor,
                ), 201
        match = _ORDER_STATUS_PATH.fullmatch(path)
        if match and method == "POST":
            return self.service.transition_work_order(
                match.group(1), body.get("status"), notes=body.get("notes"), actor=actor
            ), 200
        match = _ORDER_MATERIAL_PATH.fullmatch(path)
        if match and method == "POST":
            return self.service.consume_material(
                match.group(1), body.get("inventory_item_id"), body.get("quantity"), actor=actor
            ), 200
        if path == "/api/v1/audit-events" and method == "GET":
            return {"items": self.service.list_audit_events(
                entity_type=self._query_value(query, "entity_type"), limit=limit
            )}, 200
        if path == "/api/v1/quotes/alteration-estimate" and method == "POST":
            return self.service.estimate_alteration(
                body.get("labor_amount"), body.get("material_amount", 0),
                complexity_multiplier=body.get("complexity_multiplier", 1),
                urgency_multiplier=body.get("urgency_multiplier", 1), tax_rate=body.get("tax_rate", 0),
                currency=body.get("currency", "INR"),
            ), 200
        known_paths = {
            "/api/v1/dashboard", "/api/v1/customers", "/api/v1/garments", "/api/v1/measurements",
            "/api/v1/inventory/items", "/api/v1/work-orders", "/api/v1/audit-events",
            "/api/v1/quotes/alteration-estimate", "/api/v1/openapi.json",
        }
        if path in known_paths or _STOCK_MOVEMENT_PATH.fullmatch(path) or _ORDER_STATUS_PATH.fullmatch(path) or _ORDER_MATERIAL_PATH.fullmatch(path):
            return {"error": "method_not_allowed"}, 405
        return {"error": "not_found"}, 404

    @staticmethod
    def _query_value(query: dict[str, list[str]], key: str) -> str | None:
        values = query.get(key)
        return values[0] if values else None

    @classmethod
    def _query_int(cls, query: dict[str, list[str]], key: str, default: int) -> int:
        value = cls._query_value(query, key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError as exc:
            raise ValidationError(f"query parameter {key} must be an integer") from exc

    @staticmethod
    def _respond(
        start_response: Callable[..., Any], status: int, payload: dict[str, Any],
        headers: list[tuple[str, str]] | None = None,
    ) -> list[bytes]:
        phrase = {200: "OK", 201: "Created", 400: "Bad Request", 401: "Unauthorized",
                  404: "Not Found", 405: "Method Not Allowed", 409: "Conflict",
                  500: "Internal Server Error", 503: "Service Unavailable"}.get(status, "Error")
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        response_headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        response_headers.extend(headers or [])
        start_response(f"{status} {phrase}", response_headers)
        return [body]


def create_app(
    service: ProjectService | None = None, *, api_key: str | None = None,
    max_request_bytes: int = 65536,
) -> StitchApplication:
    """Build a WSGI application; tests should pass an explicit in-memory service and key."""
    return StitchApplication(service or ProjectService(), api_key=api_key,
                             max_request_bytes=max_request_bytes)
