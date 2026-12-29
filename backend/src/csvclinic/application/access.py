"""Contexte d'appel : qui agit, et dans quel espace."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.workspace.entities import Membership


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    membership: Membership | None

    def require_membership(self) -> Membership:
        if self.membership is None:
            raise DomainError(
                ErrorKind.FORBIDDEN, "NO_WORKSPACE", "Vous n'appartenez à aucun espace."
            )
        return self.membership

    def membership_or_not_found(self) -> Membership:
        """Pour les lectures : un utilisateur hors espace ne voit aucune ressource."""
        if self.membership is None:
            raise DomainError(ErrorKind.NOT_FOUND, "NOT_FOUND", "Ressource introuvable.")
        return self.membership
