"""Fabrique de l'application FastAPI : middlewares, gestion d'erreurs et routes sous /api/v1."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from csvclinic.bootstrap import Adapters, build_container
from csvclinic.infrastructure.settings import Settings
from csvclinic.interfaces.http.errors import install_error_handlers
from csvclinic.interfaces.http.middleware import install_cors, install_request_middleware
from csvclinic.interfaces.http.routes import auth, csv_jobs, health, limits, profiles, workspace

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, adapters: Adapters | None = None) -> FastAPI:
    settings = settings or Settings()
    docs_path = f"{API_PREFIX}/docs" if settings.docs_enabled else None
    openapi_path = f"{API_PREFIX}/openapi.json" if settings.docs_enabled else None
    app = FastAPI(
        title="CSVClinic API",
        version="1.0.0",
        docs_url=docs_path,
        openapi_url=openapi_path,
        redoc_url=None,
    )
    app.state.container = build_container(settings, adapters)

    install_cors(app, settings)
    install_request_middleware(app, settings)
    install_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)
    for module in (health, limits, auth, workspace, csv_jobs, profiles):
        api.include_router(module.router)
    app.include_router(api)
    return app
