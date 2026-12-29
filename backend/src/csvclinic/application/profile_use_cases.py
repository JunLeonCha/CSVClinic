"""Use cases des profils de nettoyage : règles réutilisables et historique de leurs versions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from csvclinic.application.access import Principal
from csvclinic.application.ports import (
    Clock,
    IdGenerator,
    ProfileVersionEntry,
    UnitOfWorkFactory,
)
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import CleaningProfile, ProfileName
from csvclinic.domain.errors import DomainError, ErrorKind


def _profile_not_found() -> DomainError:
    return DomainError(ErrorKind.NOT_FOUND, "PROFILE_NOT_FOUND", "Profil introuvable.")


def _name_taken() -> DomainError:
    return DomainError(
        ErrorKind.CONFLICT,
        "PROFILE_NAME_TAKEN",
        "Un profil porte déjà ce nom dans cet espace.",
        field="name",
    )


class ListCleaningProfiles:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(
        self, principal: Principal, *, offset: int, limit: int
    ) -> tuple[list[CleaningProfile], int]:
        if principal.membership is None:
            return [], 0
        with self._uow_factory() as uow:
            return uow.profiles.list_profiles(
                principal.membership.workspace_id, offset=offset, limit=limit
            )


class CreateCleaningProfile:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        ids: IdGenerator,
        clock: Clock,
    ) -> None:
        self._uow_factory = uow_factory
        self._ids = ids
        self._clock = clock

    def execute(
        self, principal: Principal, *, name: str, options: CleaningOptions
    ) -> CleaningProfile:
        membership = principal.require_membership()
        parsed = ProfileName.parse(name)
        now: datetime = self._clock.now()
        with self._uow_factory() as uow:
            if uow.profiles.find_by_name(membership.workspace_id, parsed.value) is not None:
                raise _name_taken()
            profile = CleaningProfile.create(
                profile_id=self._ids.new_id(),
                workspace_id=membership.workspace_id,
                name=parsed,
                options=options,
                actor=principal.user_id,
                now=now,
            )
            uow.profiles.add(profile)
            uow.commit()
        return profile


class GetCleaningProfile:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, principal: Principal, *, profile_id: UUID) -> CleaningProfile:
        membership = principal.membership_or_not_found()
        with self._uow_factory() as uow:
            profile = uow.profiles.get(profile_id, membership.workspace_id)
        if profile is None:
            raise _profile_not_found()
        return profile


class ReviseCleaningProfile:
    """Renomme le profil et/ou enregistre une nouvelle version des règles."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        principal: Principal,
        *,
        profile_id: UUID,
        name: str,
        options: CleaningOptions,
    ) -> CleaningProfile:
        membership = principal.membership_or_not_found()
        parsed = ProfileName.parse(name)
        now = self._clock.now()
        with self._uow_factory() as uow:
            profile = uow.profiles.get_for_update(profile_id, membership.workspace_id)
            if profile is None:
                raise _profile_not_found()
            if not membership.can_manage(profile.created_by):
                raise DomainError(
                    ErrorKind.FORBIDDEN,
                    "ACTION_NOT_ALLOWED",
                    "Seul l'administrateur ou l'auteur du profil peut le modifier.",
                )
            if parsed != profile.name:
                taken = uow.profiles.find_by_name(membership.workspace_id, parsed.value)
                if taken is not None and taken.id != profile.id:
                    raise _name_taken()
            new_version = profile.revise(
                name=parsed,
                options=options,
                actor=principal.user_id,
                now=now,
            )
            uow.profiles.save(profile, new_version=new_version is not None)
            uow.commit()
        return profile


class ListProfileVersions:
    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(
        self,
        principal: Principal,
        *,
        profile_id: UUID,
        offset: int,
        limit: int,
    ) -> tuple[list[ProfileVersionEntry], int]:
        membership = principal.membership_or_not_found()
        with self._uow_factory() as uow:
            if uow.profiles.get(profile_id, membership.workspace_id) is None:
                raise _profile_not_found()
            return uow.profiles.list_versions(profile_id, offset=offset, limit=limit)


class DeleteCleaningProfile:
    """Supprime le profil et son historique. Les jobs gardent le nom et la version utilisés."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, principal: Principal, *, profile_id: UUID) -> None:
        membership = principal.membership_or_not_found()
        with self._uow_factory() as uow:
            profile = uow.profiles.get_for_update(profile_id, membership.workspace_id)
            if profile is None:
                raise _profile_not_found()
            if not membership.can_manage(profile.created_by):
                raise DomainError(
                    ErrorKind.FORBIDDEN,
                    "ACTION_NOT_ALLOWED",
                    "Seul l'administrateur ou l'auteur du profil peut le supprimer.",
                )
            uow.profiles.delete(profile_id)
            uow.commit()
