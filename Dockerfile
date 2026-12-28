FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STITCH_HOST=0.0.0.0 \
    STITCH_PORT=8000 \
    STITCH_DATABASE_PATH=/data/stitch.sqlite3

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir ".[server]" \
    && groupadd --system stitch \
    && useradd --system --gid stitch --create-home stitch \
    && mkdir -p /data \
    && chown -R stitch:stitch /app /data

USER stitch
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
CMD ["gunicorn", "--workers", "2", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "--error-logfile", "-", "stitch_sewing_tracking_inventory_and_clothing_hub.wsgi:application"]
