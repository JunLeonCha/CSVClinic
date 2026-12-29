# syntax=docker/dockerfile:1
# Une seule image pour l'API, le worker, le planificateur et la migration (même code, même dépendances).

FROM python:3.12-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv
RUN pip install --no-cache-dir "uv>=0.8"
WORKDIR /app
# Les dépendances d'abord : cette couche reste en cache tant que le lock ne change pas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --frozen --no-dev


FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
WORKDIR /app
COPY --from=builder /app /app
RUN mkdir -p /data/uploads && chown -R app:app /data/uploads
USER app
EXPOSE 8000
CMD ["uvicorn", "csvclinic.interfaces.http.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
