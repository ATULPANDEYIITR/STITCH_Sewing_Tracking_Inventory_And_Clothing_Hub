"""Gunicorn WSGI target used by the container runtime."""
from .api import create_app
from .service import ProjectService
from .settings import Settings

_settings = Settings.from_env()
if not _settings.api_key:
    raise RuntimeError("STITCH_API_KEY must be configured before serving the WSGI application")
_service = ProjectService(_settings.database_path)
application = create_app(
    _service,
    api_key=_settings.api_key,
    max_request_bytes=_settings.max_request_bytes,
)
