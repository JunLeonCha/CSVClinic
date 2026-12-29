"""Profils de nettoyage : règles réutilisables, versionnées (historique des règles).

Chaque modification des règles crée une version. Un job garde la trace du profil et de la version
utilisés (`RulesSource`) : on sait toujours quelles règles ont réellement été appliquées.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.errors import DomainError, ErrorKind

PROFILE_NAME_MAX_LENGTH = 80
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ProfileName:
    value: str

    @classmethod
    def parse(cls, raw: str) -> ProfileName:
        cleaned = raw.strip()
        if (
            not cleaned
            or len(cleaned) > PROFILE_NAME_MAX_LENGTH
            or _CONTROL_CHARACTERS.search(cleaned)
        ):
            raise DomainError(
                ErrorKind.VALIDATION,
                "INVALID_PROFILE_NAME",
                f"Le nom doit contenir entre 1 et {PROFILE_NAME_MAX_LENGTH} caractères.",
                field="name",
            )
        return cls(cleaned)


@dataclass(frozen=True)
class RulesSource:
    """Trace des règles d'un job : le profil et la version figés au lancement.

    `profile_id` devient None si le profil est supprimé ; le nom et la version restent lisibles.
    """

    profile_id: UUID | None
    profile_name: str
    profile_version: int


@dataclass(frozen=True)
class ProfileVersion:
    number: int
    options: CleaningOptions
    changed_by: UUID
    changed_at: datetime


@dataclass
class CleaningProfile:
    id: UUID
    workspace_id: UUID
    name: ProfileName
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    current: ProfileVersion

    @classmethod
    def create(
        cls,
        *,
        profile_id: UUID,
        workspace_id: UUID,
        name: ProfileName,
        options: CleaningOptions,
        actor: UUID,
        now: datetime,
    ) -> CleaningProfile:
        return cls(
            id=profile_id,
            workspace_id=workspace_id,
            name=name,
            created_by=actor,
            created_at=now,
            updated_at=now,
            current=ProfileVersion(number=1, options=options, changed_by=actor, changed_at=now),
        )

    @property
    def version(self) -> int:
        return self.current.number

    def revise(
        self,
        *,
        name: ProfileName,
        options: CleaningOptions,
        actor: UUID,
        now: datetime,
    ) -> ProfileVersion | None:
        """Renomme et/ou crée une version. Retourne la nouvelle version, ou None (nom seul)."""
        name_changed = name != self.name
        rules_changed = options != self.current.options
        if not name_changed and not rules_changed:
            raise DomainError(
                ErrorKind.VALIDATION, "NO_CHANGE", "Aucune modification à enregistrer."
            )
        if name_changed:
            self.name = name
        self.updated_at = now
        if not rules_changed:
            return None
        self.current = ProfileVersion(
            number=self.current.number + 1,
            options=options,
            changed_by=actor,
            changed_at=now,
        )
        return self.current

    def rules_source(self) -> RulesSource:
        return RulesSource(
            profile_id=self.id,
            profile_name=self.name.value,
            profile_version=self.current.number,
        )
