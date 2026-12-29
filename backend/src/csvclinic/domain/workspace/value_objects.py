"""Rôles et politique de rétention d'un espace de travail."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from csvclinic.domain.errors import DomainError, ErrorKind

MIN_RETENTION_HOURS: Final = 1
MAX_RETENTION_HOURS: Final = 24  # CV-07 : conservation maximale de 24 h


class Role(StrEnum):
    ADMIN = "ADMIN"  # administrateur du compte : espace, membres, rétention
    ANALYST = "ANALYST"  # analyste : importe, lance, télécharge ses fichiers


@dataclass(frozen=True)
class RetentionPolicy:
    hours: int

    @classmethod
    def of(cls, hours: int) -> RetentionPolicy:
        if not MIN_RETENTION_HOURS <= hours <= MAX_RETENTION_HOURS:
            raise DomainError(
                ErrorKind.VALIDATION,
                "RETENTION_OUT_OF_RANGE",
                f"La rétention doit être comprise entre {MIN_RETENTION_HOURS} et "
                f"{MAX_RETENTION_HOURS} heures.",
                field="retentionHours",
            )
        return cls(hours)
