# Development roadmap

This roadmap is based on the baseline assessment in assessment.md. The first release focuses on a reliable single-workshop backend; the later items require additional product and deployment decisions.

## Architecture and domain

1. Establish one installable domain package and keep app/ as compatibility facades. **Implemented**
2. Introduce typed application errors and centralized validation. **Implemented**
3. Add versioned SQLite schema, constraints, and indexes. **Implemented**
4. Preserve the original generic record interface while backing it with durable storage. **Implemented**

## Application modules and business features

5. Customer registry with normalized contact validation. **Implemented**
6. Garment catalogue linked to customers. **Implemented**
7. Append-only measurement profiles with unit and field validation. **Implemented**
8. Alteration pricing with labor, material, complexity, urgency, and tax inputs. **Implemented**
9. Work orders with unique references and due dates. **Implemented**
10. Work-order lifecycle state machine and transition history. **Implemented**
11. Fabric and notions catalogue with opening balances. **Implemented**
12. Stock receipts/issues, shortage prevention, and low-stock alerts. **Implemented**
13. Work-order-linked material consumption. **Implemented**
14. Operational dashboard and delivered-order value reporting. **Implemented**

## API, security, and operations

15. Versioned JSON endpoints for the core workflows. **Implemented**
16. Bearer-key authentication, bounded request parsing, fail-closed configuration, and safe error responses. **Implemented**
17. Append-only application audit events. **Implemented**
18. Container runtime, non-root user, read-only root filesystem, and persistent volume. **Implemented**
19. Online SQLite backup utility with integrity verification. **Implemented**
20. Multi-version Python CI, lint, coverage gate, wheel build, and dependency audit. **Implemented in workflow; remote execution pending verification**

## Testing and documentation

21. Unit tests for service validation and lifecycle rules. **Implemented**
22. Integration tests for stock consumption and transactional behavior. **Implemented**
23. WSGI API tests for authorization, request validation, status codes, and main workflows. **Implemented**
24. Architecture, API, deployment, backup, and baseline assessment guides. **Implemented**

## Next release candidates

25. Add per-user identity, role-based access control, tenant/workshop scoping, and credential rotation.
26. Add PostgreSQL repository adapter and forward-only migration system for multi-instance use.
27. Add customer privacy/consent records, retention policies, data export, and erasure workflows.
28. Add supplier purchase orders, goods-received notes, and stock reconciliation/audit reports.
29. Add production scheduling, operator assignment, operation-level routing, and capacity planning.
30. Add invoices, payment reconciliation, tax configuration by jurisdiction, and accounting exports.
31. Add frontend web client and role-specific dashboards after UI requirements are agreed.
32. Add notifications (due-date reminders, low-stock alerts) through explicitly configured providers.
33. Add observability with structured log correlation, metrics, tracing, alerting, and uptime checks.
34. Add load tests, threat modelling, restore drills, and external security review before internet-facing launch.

Items marked as implemented describe code added in this branch. They do not imply a remote CI run, a deployed service, external integration, or independent security certification.
