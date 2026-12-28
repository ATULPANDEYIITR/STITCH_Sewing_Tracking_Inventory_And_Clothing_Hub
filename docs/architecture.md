# Architecture and data design

## Current application shape

STITCH follows a small layered architecture while keeping the runtime dependency-free:

1. **HTTP boundary (api.py)** parses bounded JSON requests, authenticates bearer credentials, maps expected errors to HTTP responses, and exposes versioned resources.
2. **Application services (service.py)** implement customer, garment, measurement, inventory, work-order, quote, dashboard, and audit use cases.
3. **Persistence (database.py)** owns the SQLite connection, schema version, foreign-key enforcement, WAL mode for file-backed databases, and serialized BEGIN IMMEDIATE write transactions.
4. **Domain constants and records (models.py)** define accepted units, measurement attributes, status values, and lifecycle transitions.
5. **Compatibility facades (app/)** preserve the original import paths while delegating to the installable service package.

The original scaffold was framework-neutral and had an in-memory generic record service. That public service shape remains available through ProjectService.create/get/list, but those records now persist in SQLite when a file-backed path is supplied.

## Core relationships

- A customer owns zero or more garments, measurement profiles, and work orders.
- A garment belongs to exactly one customer. A work order may refer to one of that customer's garments.
- Measurement profiles are append-only snapshots, not mutable fields on a customer. Each profile records a unit, label, values, and timestamp.
- Inventory items maintain a current quantity and monotonically increasing version. Every receipt or issue creates a stock movement with signed quantity and resulting balance.
- Work orders move only through the configured state graph. Each transition creates a work-order event.
- Material consumption creates a work-order material row and a linked stock issue in one transaction.
- Audit events record application-level changes with actor labels and structured event data.

## Work-order state graph

    DRAFT -> CONFIRMED -> IN_PROGRESS -> READY -> DELIVERED
       \          \             \
        +----------+---------------> CANCELLED

Cancellation is allowed from DRAFT, CONFIRMED, and IN_PROGRESS. DELIVERED and CANCELLED are terminal. A work order cannot skip stages or move backwards.

## Data integrity and transaction boundaries

Foreign keys are enabled on every SQLite connection. Names, units, statuses, dates, quantities, currency codes, and amounts are validated before persistence. SQL values are parameterized. Stock changes use BEGIN IMMEDIATE, read the current balance inside the write transaction, reject a negative resulting balance, update the inventory version, write a ledger entry, and append an audit event before committing.

Monetary amounts are stored as integer minor units to avoid binary floating-point arithmetic for currency. Inventory quantities support up to three decimal places and are stored as SQLite REAL values; applications requiring metrology-grade precision should move quantities to integer base units or a decimal-capable database design.

The database migration version is recorded in PRAGMA user_version. Version 1 creates the initial schema and indexes. Future schema changes must add forward-only migrations and tests; do not edit a released migration in place.

## Security boundaries

All API routes except /health require a bearer key. Missing server-side key configuration fails closed with HTTP 503. Supplied credentials are compared with hmac.compare_digest. Request bodies are capped; invalid JSON, validation errors, conflicts, and missing resources receive bounded error responses. Internal exceptions are logged server-side but are not returned to callers. Responses include Cache-Control: no-store and X-Content-Type-Options: nosniff.

The current shared-key mechanism is not user identity or role-based authorization. The X-STITCH-ACTOR header is an audit label and must not be treated as verified identity. Do not use this configuration for a multi-tenant service without an identity provider, per-user authorization, tenant scoping, key rotation, rate limiting, and security review.

## Scaling decisions

SQLite plus a single process is a practical starting point for one workshop and a modest workload. WAL and short write transactions improve local concurrency, but a single SQLite file is not a multi-node database. For concurrent workshops, shared access, or horizontally scaled API instances, add a PostgreSQL repository adapter, database migration tooling, connection pooling, and integration tests against the selected production database.
