"""Ports : contrats que l'application attend de l'extérieur. Implémentés par `infrastructure`."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import TracebackType
from typing import BinaryIO, Protocol, Self
from uuid import UUID

from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.pipeline import SeenRows
from csvclinic.domain.cleaning.profile import CleaningProfile, ProfileVersion
from csvclinic.domain.cleaning.table import Row
from csvclinic.domain.identity.entities import AuthSession, User
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import Membership, Workspace, WorkspaceMember


class Clock(Protocol):
    def now(self) -> datetime: ...


class IdGenerator(Protocol):
    def new_id(self) -> UUID: ...


class PasswordHasher(Protocol):
    def hash(self, raw_password: str) -> str: ...

    def verify(self, raw_password: str, hashed: str) -> bool: ...


class SessionTokens(Protocol):
    def new_token(self) -> str: ...

    def fingerprint(self, token: str) -> str: ...


class TableCodec(Protocol):
    def iter_chunks(
        self,
        source: BinaryIO,
        *,
        delimiter: str,
        chunk_rows: int,
    ) -> Iterator[list[Row]]:
        """Lignes par morceaux, en-tête compris. Lève MALFORMED_CSV ou INVALID_ENCODING."""
        ...

    def encode_rows(self, rows: Sequence[Row], *, delimiter: str) -> bytes: ...

    def begin_output(self) -> bytes:
        """Octets à écrire en tête de l'export (marque UTF-8 pour les tableurs)."""
        ...


class StorageError(Exception):
    """Échec d'E/S sur le stockage de fichiers."""


class StoredObjectMissingError(StorageError):
    """Le fichier demandé n'existe pas (purgé, jamais écrit, ou volume absent)."""


class FileStorage(Protocol):
    def open_write(self, key: str) -> AbstractContextManager[BinaryIO]:
        """Écriture atomique : le fichier n'apparaît qu'à la sortie normale du bloc `with`."""
        ...

    def open_read(self, key: str) -> AbstractContextManager[BinaryIO]:
        """Lève `StoredObjectMissingError` si la clé n'existe pas."""
        ...

    def size(self, key: str) -> int: ...

    def sha256(self, key: str) -> str: ...

    def delete_folder(self, folder: str) -> None:
        """Supprime un dossier et son contenu. Idempotent."""
        ...


class SeenRowsStore(Protocol):
    def open(self) -> AbstractContextManager[SeenRows]:
        """Index des doublons, valable le temps d'un traitement."""
        ...


class RateLimiter(Protocol):
    def hit(self, bucket: str, *, limit: int, window: timedelta) -> None:
        """Lève `DomainError` (RATE_LIMITED) une fois la limite atteinte sur la fenêtre."""
        ...


class UserRepository(Protocol):
    def add(self, user: User) -> None: ...

    def get(self, user_id: UUID) -> User | None: ...

    def get_by_email(self, email: Email) -> User | None: ...


class SessionRepository(Protocol):
    def add(self, session: AuthSession) -> None: ...

    def get(self, session_id: str) -> AuthSession | None: ...

    def delete(self, session_id: str) -> None: ...


class WorkspaceRepository(Protocol):
    def add(self, workspace: Workspace) -> None: ...

    def get(self, workspace_id: UUID) -> Workspace | None: ...

    def save(self, workspace: Workspace) -> None: ...

    def get_membership(self, user_id: UUID) -> Membership | None: ...

    def add_membership(self, membership: Membership, *, joined_at: datetime) -> None: ...

    def remove_membership(self, workspace_id: UUID, user_id: UUID) -> None: ...

    def count_admins(self, workspace_id: UUID) -> int: ...

    def list_members(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[WorkspaceMember], int]: ...


class CsvJobRepository(Protocol):
    def add(self, job: CsvJob) -> None: ...

    def save(self, job: CsvJob) -> None: ...

    def find_visible(self, job_id: UUID, workspace_id: UUID, now: datetime) -> CsvJob | None:
        """Job de l'espace, non expiré. Un job hors espace ou expiré est invisible."""
        ...

    def find_visible_for_update(
        self, job_id: UUID, workspace_id: UUID, now: datetime
    ) -> CsvJob | None: ...

    def get_for_update(self, job_id: UUID) -> CsvJob | None:
        """Accès interne (worker) sans filtre d'espace, verrou pris sur la ligne."""
        ...

    def list_visible(
        self,
        workspace_id: UUID,
        now: datetime,
        *,
        status: JobStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[list[CsvJob], int]: ...

    def claim_next(self, now: datetime, *, lease: timedelta) -> CsvJob | None:
        """Premier job réservable, verrouillé avec SKIP LOCKED (un seul worker par job)."""
        ...

    def list_purgeable(self, now: datetime, *, lease: timedelta, limit: int) -> list[CsvJob]: ...

    def delete(self, job_id: UUID) -> None: ...


@dataclass(frozen=True)
class ProfileVersionEntry:
    """Une version de l'historique, avec l'adresse de son auteur."""

    version: ProfileVersion
    changed_by_email: str


class CleaningProfileRepository(Protocol):
    def add(self, profile: CleaningProfile) -> None:
        """Insère le profil et sa version courante."""
        ...

    def get(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None: ...

    def get_for_update(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None: ...

    def find_by_name(self, workspace_id: UUID, name: str) -> CleaningProfile | None: ...

    def save(self, profile: CleaningProfile, *, new_version: bool) -> None:
        """Met à jour le profil ; ajoute sa version courante à l'historique si `new_version`."""
        ...

    def get_version(self, profile_id: UUID, number: int) -> ProfileVersion | None: ...

    def list_profiles(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[CleaningProfile], int]: ...

    def list_versions(
        self, profile_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[ProfileVersionEntry], int]: ...

    def delete(self, profile_id: UUID) -> None: ...


class UnitOfWork(Protocol):
    users: UserRepository
    sessions: SessionRepository
    workspaces: WorkspaceRepository
    jobs: CsvJobRepository
    profiles: CleaningProfileRepository

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...


UnitOfWorkFactory = Callable[[], UnitOfWork]
