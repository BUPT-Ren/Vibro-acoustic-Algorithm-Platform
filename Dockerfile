FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    VIBRO_HOST=0.0.0.0 \
    VIBRO_PORT=8000 \
    VIBRO_STATE_DB=/app/runtime/state.db \
    VIBRO_UPLOAD_DIR=/app/runtime/uploads \
    VIBRO_OUTPUT_DIR=/app/runtime/outputs \
    VIBRO_RUN_DIR=/app/runtime/run \
    VIBRO_DATA_ROOT=/app/data \
    VIBRO_DATA_SOURCES_FILE=/app/runtime/data_sources.json \
    VIBRO_LOG_FORMAT=json

WORKDIR /app

COPY pyproject.toml setup.py README.md ./
COPY vibroacoustic ./vibroacoustic
RUN python -m pip install --no-cache-dir ".[full]"

COPY webapp ./webapp
COPY scripts/__init__.py ./scripts/__init__.py
COPY scripts/deploy ./scripts/deploy

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/runtime/uploads /app/runtime/outputs /app/runtime/run /app/data \
    && chown -R appuser:appuser /app/runtime /app/data

USER appuser

EXPOSE 8000
VOLUME ["/app/runtime"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

CMD ["python", "webapp/server.py"]
