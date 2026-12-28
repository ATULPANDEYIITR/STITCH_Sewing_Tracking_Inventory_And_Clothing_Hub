# STITCH: Sewing Tracking, Inventory and Clothing Hub

STITCH is a Python application core and versioned JSON API for independent tailors and small sewing workshops. It connects customer records, garment details, measurement history, fabric and notions inventory, alteration work orders, material consumption, operational reporting, and audit events.

> **Deployment status:** This repository now includes persistent SQLite storage, a protected API boundary, tests, and a container configuration. Before exposing it to the public internet, deploy behind HTTPS, rotate a unique API key, configure backups and monitoring, and add individual user identities and role-based authorization for multi-user production use.

## Capabilities

- Customer and garment registration with ownership validation.
- Append-only measurement profiles with validated units and named body measurements.
- Inventory catalogue with opening stock, receipts, issues, reorder thresholds, and a stock movement ledger.
- Work orders with due dates, quotations, a constrained lifecycle, status history, and material consumption.
- Atomic stock deductions that reject insufficient inventory and prevent negative balances.
- Alteration price estimates with labor, materials, complexity, urgency, and tax inputs.
- Operational dashboard metrics and append-only audit events.
- SQLite schema versioning, foreign keys, WAL mode for file-backed databases, and explicit write transactions.
- Versioned WSGI JSON API with bearer-key protection, request size limits, and fail-closed authentication.
- Docker deployment, a verified SQLite backup utility, and CI across Python 3.10–3.13.

## Technology

- Python 3.10+
- Standard-library domain and HTTP implementation
- SQLite 3
- WSGI runtime
- pytest, pytest-cov, and Ruff for development checks

The core has no runtime third-party dependencies. The app/ package is retained as a compatibility facade for the original domain-module paths; business rules live in the installable src/ package.

## Quick start

Create and activate a virtual environment, then run:

    python -m venv .venv
    python -m pip install -e ".[dev]"
    python -m pytest

On Windows PowerShell, activate with .venv\Scripts\Activate.ps1. On Linux or macOS, use source .venv/bin/activate.

## Run the API locally

Create a unique API key and set the configuration. Do not reuse the example value in production.

Linux/macOS:

    export STITCH_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export STITCH_DATABASE_PATH="./data/stitch.sqlite3"
    python -m stitch_sewing_tracking_inventory_and_clothing_hub

Windows PowerShell:

    $env:STITCH_API_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
    $env:STITCH_DATABASE_PATH = ".\data\stitch.sqlite3"
    python -m stitch_sewing_tracking_inventory_and_clothing_hub

The API listens on http://127.0.0.1:8000 by default. GET /health is public and reports database health. All /api/v1 routes require Authorization: Bearer followed by the configured STITCH_API_KEY.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /health | Database health check |
| GET | /api/v1/openapi.json | API document |
| GET / POST | /api/v1/customers | List or create customers |
| GET / POST | /api/v1/garments | List or create garments |
| POST | /api/v1/measurements | Append a measurement profile |
| GET / POST | /api/v1/inventory/items | List or create stock items |
| POST | /api/v1/inventory/items/{item_id}/movements | Receive or issue stock |
| GET / POST | /api/v1/work-orders | List or create work orders |
| POST | /api/v1/work-orders/{order_id}/status | Advance a work-order status |
| POST | /api/v1/work-orders/{order_id}/materials | Consume stock for an order |
| GET | /api/v1/dashboard | Workshop metrics |
| GET | /api/v1/audit-events | Audit history |
| POST | /api/v1/quotes/alteration-estimate | Calculate an alteration estimate |

See docs/api.md for payload examples and docs/architecture.md for the data model and transaction boundaries.

## Docker Compose

Copy .env.example to .env, replace the sample key with a random secret, then run:

    docker compose up --build -d
    docker compose ps

The container runs Gunicorn with two worker processes as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and persists the SQLite database in the stitch-data volume. Port 8000 is bound to loopback by default. Put a TLS-terminating reverse proxy in front of it before remote access.

## Backups

Create a consistent backup with SQLite's online backup API:

    python scripts/backup_database.py ./data/stitch.sqlite3 ./backups/stitch-backup.sqlite3

The utility performs an integrity check before replacing the destination. Schedule backups externally and test restoration as part of operations.

## Quality checks

    ruff check src app tests scripts
    pytest --cov=stitch_sewing_tracking_inventory_and_clothing_hub --cov-report=term-missing
    python -m compileall -q src app scripts

GitHub Actions runs lint, tests with a 65% coverage floor, wheel packaging, and a dependency audit. Local test results do not guarantee that every deployment environment is configured correctly.

## Project structure

    .github/workflows/ci.yml       CI, lint, test, build, dependency audit
    app/                           Compatibility facades for original modules
    src/stitch_sewing_tracking_inventory_and_clothing_hub/
      api.py                       Authenticated versioned WSGI API
      cli.py / __main__.py         Runtime entry points
      database.py                  SQLite schema and transaction manager
      errors.py                    Typed application errors
      models.py                    Domain constants and compatibility model
      service.py                   Customer, garment, stock and order use cases
      settings.py                  Environment configuration
    docs/                          Assessment, roadmap, API, architecture, operations
    scripts/backup_database.py     Verified online SQLite backup
    tests/                         Domain, persistence, API and database tests

## Important limitations

The application uses a single shared bearer key rather than individual accounts, tenant isolation, or role-based access control. The local Python module entry point uses the Python standard-library development WSGI server; the container uses Gunicorn. Neither provides HTTPS termination, multi-user identity, rate limiting, centralized monitoring, or a managed database by itself. SQLite is appropriate for a single-node workshop deployment; evaluate PostgreSQL before multi-instance or high-concurrency operation. Customer measurement data is personal data: apply access controls, retention rules, backups, and applicable privacy requirements in your deployment.

## License

MIT. See LICENSE.
