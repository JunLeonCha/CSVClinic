"""Erreurs métier.

La catégorie (`ErrorKind`) décrit le problème, pas le protocole : c'est l'interface HTTP
qui la traduit en statut. Un message d'erreur ne contient jamais de détail technique.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any


class ErrorKind(StrEnum):
    VALIDATION = "VALIDATION"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    RATE_LIMITED = "RATE_LIMITED"
    UNAVAILABLE = "UNAVAILABLE"


class DomainError(Exception):
    """Erreur attendue, lisible par l'utilisateur."""

    def __init__(
        self,
        kind: ErrorKind,
        code: str,
        message: str,
        *,
        field: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.code = code
        self.message = message
        self.field = field
        self.details: dict[str, Any] = dict(details or {})


def invalid_state() -> DomainError:
    return DomainError(ErrorKind.CONFLICT, "INVALID_STATE", "Opération impossible dans cet état.")
