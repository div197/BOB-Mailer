# syntax=docker/dockerfile:1.7
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:${PATH}"

COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /uvx /bin/

WORKDIR /app

# Install locked runtime dependencies first for layer caching.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY templates ./templates

RUN uv sync --frozen --no-dev \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin bob \
    && mkdir -p /data \
    && chown -R bob:bob /app /data

USER bob

ENV APP_ENV=production \
    DEBUG=False \
    API_HOST=0.0.0.0 \
    API_PORT=8080 \
    DATABASE_URL=sqlite:////data/bob_mailer.db

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health/live', timeout=3)"]

ENTRYPOINT ["bob-mailer"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8080"]
