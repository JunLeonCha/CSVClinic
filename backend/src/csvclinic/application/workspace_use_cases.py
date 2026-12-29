"""Use cases de l'espace : lecture, rétention et gestion des membres (administrateur uniquement)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from csvclinic.application.access import Principal
from csvclinic.application.ports import Clock, UnitOfWorkFactory
from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import (
    Membership,
    Workspace,
    WorkspaceMember,
    ensure_admin_remains,
)
from csvclinic.domain.workspace.value_objects import Role


class GetWorkspace:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, principal: Principal) -> tuple[Workspace, Membership]:
        membership = principal.membership_or_not_found()
        with self._uow_factory() as uow:
            workspace = uow.workspaces.get(membership.workspace_id)
            if workspace is None:
                raise DomainError(ErrorKind.NOT_FOUND, "NOT_FOUND", "Ressource introuvable.")
            return workspace, membership


class UpdateRetention:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, principal: Principal, *, hours: int) -> Workspace:
        membership = principal.require_membership()
        membership.ensure_admin()
        with self._uow_factory() as uow:
            workspace = uow.workspaces.get(membership.workspace_id)
            if workspace is None:
                raise DomainError(ErrorKind.NOT_FOUND, "NOT_FOUND", "Ressource introuvable.")
            workspace.change_retention(hours)
            uow.workspaces.save(workspace)
            uow.commit()
            return workspace


class ListMembers:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(
        self, principal: Principal, *, offset: int, limit: int
    ) -> tuple[list[WorkspaceMember], int]:
        membership = principal.require_membership()
        membership.ensure_admin()
        with self._uow_factory() as uow:
            return uow.workspaces.list_members(membership.workspace_id, offset=offset, limit=limit)


class AddMember:
    """Rattache un compte déjà inscrit à l'espace. Un compte n'appartient qu'à un seul espace."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, principal: Principal, *, email: str, role: Role) -> WorkspaceMember:
        membership = principal.require_membership()
        membership.ensure_admin()
        parsed_email = Email.parse(email)
        now: datetime = self._clock.now()
        with self._uow_factory() as uow:
            user = uow.users.get_by_email(parsed_email)
            if user is None:
                raise DomainError(
                    ErrorKind.NOT_FOUND,
                    "USER_NOT_FOUND",
                    "Aucun compte ne correspond à cette adresse.",
                    field="email",
                )
            existing = uow.workspaces.get_membership(user.id)
            if existing is not None:
                if existing.workspace_id == membership.workspace_id:
                    raise DomainError(
                        ErrorKind.CONFLICT,
                        "ALREADY_MEMBER",
                        "Ce compte est déjà membre de l'espace.",
                    )
                raise DomainError(
                    ErrorKind.CONFLICT,
                    "USER_IN_ANOTHER_WORKSPACE",
                    "Ce compte appartient déjà à un autre espace.",
                )
            added = Membership(membership.workspace_id, user.id, role)
            uow.workspaces.add_membership(added, joined_at=now)
            uow.commit()
            return WorkspaceMember(user.id, user.email, role, now)


class RemoveMember:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, principal: Principal, *, user_id: UUID) -> None:
        membership = principal.require_membership()
        membership.ensure_admin()
        with self._uow_factory() as uow:
            target = uow.workspaces.get_membership(user_id)
            if target is None or target.workspace_id != membership.workspace_id:
                raise DomainError(
                    ErrorKind.NOT_FOUND, "MEMBERSHIP_NOT_FOUND", "Membre introuvable dans l'espace."
                )
            ensure_admin_remains(target, uow.workspaces.count_admins(membership.workspace_id))
            uow.workspaces.remove_membership(membership.workspace_id, user_id)
            uow.commit()
