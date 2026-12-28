# Changelog

## 0.2.0 - 2026-12-28

- Added SQLite persistence, schema versioning, foreign keys, indexes, and atomic write transactions.
- Added customer, garment, measurement profile, inventory, work-order, pricing, dashboard, and audit services.
- Added signed stock movements, shortage prevention, linked material consumption, and a constrained work-order lifecycle.
- Added a versioned WSGI API protected by a bearer key with bounded request bodies and fail-closed authentication.
- Added container deployment, backup utility, expanded tests, CI quality gates, and operations documentation.
