"""Development and deployment entry point."""
from __future__ import annotations

import argparse
from wsgiref.simple_server import make_server

from .api import create_app
from .service import ProjectService
from .settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the STITCH HTTP API")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    settings = Settings.from_env()
    if not settings.api_key:
        raise SystemExit("STITCH_API_KEY must be configured before starting the API")
    host = args.host or settings.host
    port = args.port or settings.port
    service = ProjectService(settings.database_path)
    application = create_app(service, api_key=settings.api_key,
                             max_request_bytes=settings.max_request_bytes)
    with make_server(host, port, application) as server:
        print(f"STITCH API listening on http://{host}:{port}")
        try:
            server.serve_forever()
        finally:
            service.close()


if __name__ == "__main__":
    main()
