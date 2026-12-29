"""Middlewares : identifiant de requête, origine, taille, en-têtes de sécurité, accès."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Final
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.middleware.cors import CORSMiddleware

from csvclinic.infrastructure.settings import Settings
from csvclinic.interfaces.http.errors import error_response
from csvclinic.observability import request_id_var

logger = logging.getLogger("csvclinic.access")

UNSAFE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_REQUEST_ID_PATTERN: Final = re.compile(r"[A-Za-z0-9._-]{8,64}")
_BODY_OVERHEAD_BYTES: Final = 64 * 1024  # enveloppe multipart autour du fichier
_SECURITY_HEADERS: Final = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
_JSON_OR_CSV_TYPES: Final = ("application/json", "text/csv")


def install_request_middleware(app: FastAPI, settings: Settings) -> None:
    allowed_origins = frozenset(settings.cors_origins)
    max_request_bytes = settings.max_upload_bytes + _BODY_OVERHEAD_BYTES

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = _request_id(request)
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = _guard(request, allowed_origins, max_request_bytes)
            if response is None:
                response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            for name, value in _SECURITY_HEADERS.items():
                response.headers.setdefault(name, value)
            if response.headers.get("content-type", "").startswith(_JSON_OR_CSV_TYPES):
                response.headers.setdefault("Content-Security-Policy", "default-src 'none'")
            logger.info(
                "request.completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "durationMs": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id_var.reset(token)


def install_cors(app: FastAPI, settings: Settings) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )


def _guard(request: Request, allowed_origins: frozenset[str], max_bytes: int) -> Response | None:
    """Refuse avant tout traitement : origine non autorisée (CSRF) ou requête trop grosse."""
    if request.method in UNSAFE_METHODS:
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins:
            return error_response(403, "ORIGIN_NOT_ALLOWED", "Origine de la requête non autorisée.")
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        return error_response(
            413, "FILE_TOO_LARGE", "La requête dépasse la taille maximale autorisée."
        )
    return None


def _request_id(request: Request) -> str:
    incoming = request.headers.get("x-request-id", "")
    if _REQUEST_ID_PATTERN.fullmatch(incoming):
        return incoming
    return uuid4().hex
