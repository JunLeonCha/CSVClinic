"""Espace de travail et appartenance : chaque utilisateur appartient à au plus un espace."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role


@dataclass
class Workspace:
    id: UUID
    name: str
    retention: RetentionPolicy
    created_at: datetime

    def change_retention(self, hours: int) -> None:
        self.retention = RetentionPolicy.of(hours)


@dataclass(frozen=True)
class Membership:
    workspace_id: UUID
    user_id: UUID
    role: Role

    @property
    def is_admin(self) -> bool:
        return self.role is Role.ADMIN

    def can_manage(self, created_by: UUID) -> bool:
        """Un administrateur gère toutes les ressources de l'espace ; un membre gère les siennes."""
        return self.is_admin or created_by == self.user_id

    def ensure_admin(self) -> None:
        if not self.is_admin:
            raise DomainError(
                ErrorKind.FORBIDDEN,
                "ADMIN_REQUIRED",
                "Action réservée à l'administrateur du compte.",
            )


@dataclass(frozen=True)
class WorkspaceMember:
    user_id: UUID
    email: Email
    role: Role
    joined_at: datetime


def ensure_admin_remains(target: Membership, admin_count: int) -> None:
    """Un espace garde toujours au moins un administrateur."""
    if target.is_admin and admin_count <= 1:
        raise DomainError(
            ErrorKind.CONFLICT,
            "LAST_ADMIN",
            "Un espace doit conserver au moins un administrateur.",
        )
