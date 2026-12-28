# Operations guide

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| STITCH_API_KEY | Unset | Required bearer credential for protected API routes and server startup |
| STITCH_DATABASE_PATH | ./data/stitch.sqlite3 | SQLite database path |
| STITCH_HOST | 127.0.0.1 | Bind interface |
| STITCH_PORT | 8000 | HTTP port, 1–65535 |

Generate a high-entropy key with python -c "import secrets; print(secrets.token_urlsafe(48))". Store it in a secrets manager or protected environment variable, rotate it periodically, and never commit .env files.

## Container deployment

1. Copy .env.example to .env and set a unique API key.
2. Run docker compose up --build -d.
3. Verify docker compose ps reports the service as healthy.
4. Test curl http://127.0.0.1:8000/health.
5. Configure a reverse proxy with HTTPS, request logging, suitable timeouts, and network access controls before enabling remote clients.

The compose configuration binds the API to loopback, persists /data, runs Gunicorn with two workers as a non-root user, drops Linux capabilities, and mounts the container root filesystem read-only. The local Python module entry point uses the standard-library development server; the container uses Gunicorn. The deployment still needs host-level patching, firewall policy, secret storage, and external monitoring.

## Backup and restore

Use the online backup API so a live WAL database is copied consistently:

    python scripts/backup_database.py ./data/stitch.sqlite3 ./backups/stitch-backup.sqlite3

The destination is replaced only after an integrity check succeeds. Copy verified backups to separate protected storage. To restore, stop the API, preserve the current database, replace the database file with the verified backup, then start the service and check /health. Perform restore drills before relying on backups.

## Monitoring and incident response

- Monitor /health from the host or orchestrator.
- Collect process logs from stdout/stderr; unexpected exceptions are logged without sending stack traces to API clients.
- Alert on repeated 401/409/5xx responses, backup failures, disk exhaustion, and low stock using external monitoring.
- Restrict access to audit records and database files because customer contact details and body measurements may be sensitive personal data.
- Record retention, consent, access, and deletion requirements for the jurisdictions in which the workshop operates.

## Known operating limits

This release is a single-process WSGI/SQLite service. The API key is shared across callers, actor labels supplied by X-STITCH-ACTOR are not authenticated identities, and there is no built-in rate limiter, per-user role model, tenant isolation, or automatic scheduled backup. Use a production WSGI server or gateway and PostgreSQL before scaling to multiple application instances.
