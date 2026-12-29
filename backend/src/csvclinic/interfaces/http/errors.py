"""Erreurs HTTP : enveloppe stable `{ "error": { code, message, requestId } }`."""

from __future__ import annotations

import logging
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.observability import request_id_var

logger = logging.getLogger(__name__)

STATUS_BY_KIND: Final[dict[ErrorKind, int]] = {
    ErrorKind.VALIDATION: 400,
    ErrorKind.UNAUTHENTICATED: 401,
    ErrorKind.FORBIDDEN: 403,
    ErrorKind.NOT_FOUND: 404,
    ErrorKind.CONFLICT: 409,
    ErrorKind.PAYLOAD_TOO_LARGE: 413,
    ErrorKind.RATE_LIMITED: 429,
    ErrorKind.UNAVAILABLE: 503,
}
_HTTP_MESSAGES: Final[dict[int, tuple[str, str]]] = {
    404: ("NOT_FOUND", "Ressource introuvable."),
    405: ("METHOD_NOT_ALLOWED", "Méthode non autorisée."),
}
_FRENCH_VALIDATION_MESSAGES: Final[dict[str, str]] = {
    "missing": "Champ obligatoire.",
    "string_too_short": "Valeur trop courte.",
    "string_too_long": "Valeur trop longue.",
    "bool_parsing": "Booléen attendu (true ou false).",
    "bool_type": "Booléen attendu (true ou false).",
    "int_parsing": "Nombre entier attendu.",
    "int_type": "Nombre entier attendu.",
    "literal_error": "Valeur non autorisée.",
    "enum": "Valeur non autorisée.",
}


def error_response(
    status: int,
    code: str,
    message: str,
    *,
    headers: dict[str, str] | None = None,
    fields: list[dict[str, str]] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "requestId": request_id_var.get(),
    }
    if fields:
        error["fields"] = fields
    return JSONResponse(status_code=status, content={"error": error}, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        headers: dict[str, str] = {}
        if exc.kind is ErrorKind.RATE_LIMITED:
            headers["Retry-After"] = str(exc.details.get("retryAfterSeconds", 60))
        if exc.kind is ErrorKind.UNAVAILABLE:
            headers["Retry-After"] = "5"
        fields = [{"field": exc.field, "message": exc.message}] if exc.field else None
        return error_response(
            STATUS_BY_KIND[exc.kind], exc.code, exc.message, headers=headers, fields=fields
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            {"field": _field_name(error["loc"]), "message": _french_message(error["type"], error)}
            for error in exc.errors()
        ]
        return error_response(
            400, "VALIDATION_ERROR", "Certaines données sont invalides.", fields=fields
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, message = _HTTP_MESSAGES.get(exc.status_code, ("HTTP_ERROR", "Requête refusée."))
        return error_response(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "request.unhandled_error",
            exc_info=exc,
            extra={"method": request.method, "path": request.url.path},
        )
        return error_response(500, "INTERNAL_ERROR", "Erreur interne. Consultez le requestId.")


def _field_name(location: tuple[str | int, ...]) -> str:
    named = [str(part) for part in location if part not in ("body", "query", "path", "header")]
    return named[-1] if named else "request"


def _french_message(error_type: str, error: dict[str, Any]) -> str:
    return _FRENCH_VALIDATION_MESSAGES.get(error_type, str(error.get("msg", "Valeur invalide.")))
