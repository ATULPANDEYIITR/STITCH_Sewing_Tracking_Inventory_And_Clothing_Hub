# STITCH HTTP API

Base path: /api/v1. The API uses JSON request and response bodies. Except for GET /health, requests require Authorization: Bearer followed by the configured STITCH_API_KEY. JSON bodies are limited to 64 KiB by default. Query parameter limit accepts integers from 1 through 500.

## Health and discovery

- GET /health is unauthenticated and returns database health. It does not expose customer data.
- GET /api/v1/openapi.json returns the current OpenAPI path summary and requires authentication.

## Customers

POST /api/v1/customers accepts a JSON object such as:

    {"full_name":"Asha Sharma","phone":"9999999999","email":"asha@example.com"}

GET /api/v1/customers?limit=100 returns an items array.

## Garments and measurements

POST /api/v1/garments accepts:

    {"customer_id":"<customer-id>","name":"Blue kurta","garment_type":"Kurta","fabric_description":"Cotton"}

GET /api/v1/garments?customer_id=<customer-id> filters by customer.

POST /api/v1/measurements accepts:

    {"customer_id":"<customer-id>","label":"Winter profile","unit":"cm","measurements":{"chest":92,"waist":76,"hip":98}}

Accepted measurement keys: neck, chest, waist, hip, shoulder, sleeve_length, inseam, length, armhole, and wrist. Values must be positive numbers with at most three decimal places. Units are cm or in. Profiles are append-only.

## Inventory

POST /api/v1/inventory/items accepts:

    {"sku":"FAB-COT-001","name":"Cotton fabric","unit":"metre","quantity":18.5,"reorder_level":4,"unit_cost":125.75}

Accepted inventory units: metre, yard, piece, roll, and kg.

POST /api/v1/inventory/items/{item_id}/movements accepts:

    {"quantity_delta":-2.5,"reason":"Cutting usage","reference_id":"JOB-REF-42"}

A positive delta is a receipt. A negative delta is an issue. Resulting stock cannot be negative. GET /api/v1/inventory/items?low_stock_only=true returns items at or below their reorder threshold.

## Work orders

POST /api/v1/work-orders accepts:

    {"customer_id":"<customer-id>","title":"Alter school uniform","garment_id":"<optional-garment-id>","due_date":"2027-01-15","quoted_amount":"850.00","currency":"INR"}

POST /api/v1/work-orders/{order_id}/status accepts:

    {"status":"CONFIRMED","notes":"Customer approved the estimate"}

Allowed transitions are DRAFT to CONFIRMED to IN_PROGRESS to READY to DELIVERED. Cancellation is allowed from DRAFT, CONFIRMED, and IN_PROGRESS. Terminal statuses cannot transition further.

POST /api/v1/work-orders/{order_id}/materials accepts:

    {"inventory_item_id":"<inventory-item-id>","quantity":1.25}

This records consumption and deducts inventory in one database transaction.

## Quotes, analytics, and audit

POST /api/v1/quotes/alteration-estimate accepts:

    {"labor_amount":500,"material_amount":100,"complexity_multiplier":1.5,"urgency_multiplier":1.2,"tax_rate":0.18,"currency":"INR"}

GET /api/v1/dashboard returns counts, low-stock total, work-order status totals, delivered order value, due-soon count, and recent orders.

GET /api/v1/audit-events?entity_type=work_order&limit=100 returns application audit events. The endpoint is intended for authorized workshop operators; current authentication is a single shared key, not per-user RBAC.

## Error responses

| HTTP status | Meaning |
|---|---|
| 400 | Invalid JSON, validation failure, unsupported unit, invalid query |
| 401 | Missing or incorrect bearer key |
| 404 | Resource or route not found |
| 405 | Method is not supported for the route |
| 409 | Invalid state transition, stock shortage, or conflicting record |
| 503 | API key is not configured or database health is degraded |
| 500 | Unexpected internal error; details are logged server-side only |
