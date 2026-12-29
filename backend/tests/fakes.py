"""Adaptateurs en mémoire pour les tests unitaires : pas de base, pas de disque, pas de réseau.

Les repositories renvoient des copies, comme le ferait une base : une modification n'est
persistée que par `save` / `add`. Le stockage respecte l'atomicité : un bloc d'écriture interrompu
ne laisse aucun fichier.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import BinaryIO, Self
from uuid import UUID

from csvclinic.application.ports import ProfileVersionEntry, StoredObjectMissingError
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.pipeline import InMemorySeenRows, SeenRows
from csvclinic.domain.cleaning.profile import CleaningProfile, ProfileVersion
from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.identity.entities import AuthSession, User
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import Membership, Workspace, WorkspaceMember

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, start: datetime = T0) -> None:
        self.current = start

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


class SequentialIds:
    def __init__(self) -> None:
        self._counter = 0

    def new_id(self) -> UUID:
        self._counter += 1
        return UUID(int=self._counter)


class FakeHasher:
    def hash(self, raw_password: str) -> str:
        return f"hashed:{raw_password}"

    def verify(self, raw_password: str, hashed: str) -> bool:
        return hashed == f"hashed:{raw_password}"


class SequentialTokens:
    def __init__(self) -> None:
        self._counter = 0

    def new_token(self) -> str:
        self._counter += 1
        return f"token-{self._counter}"

    def fingerprint(self, token: str) -> str:
        return f"fp:{token}"


class MemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    @contextmanager
    def open_write(self, key: str) -> Iterator[BinaryIO]:
        buffer = io.BytesIO()
        yield buffer
        # Atteint seulement si le bloc s'est terminé sans erreur : écriture atomique.
        self.files[key] = buffer.getvalue()

    @contextmanager
    def open_read(self, key: str) -> Iterator[BinaryIO]:
        if key not in self.files:
            raise StoredObjectMissingError(key)
        yield io.BytesIO(self.files[key])

    def size(self, key: str) -> int:
        if key not in self.files:
            raise StoredObjectMissingError(key)
        return len(self.files[key])

    def sha256(self, key: str) -> str:
        if key not in self.files:
            raise StoredObjectMissingError(key)
        return hashlib.sha256(self.files[key]).hexdigest()

    def read_bytes(self, key: str) -> bytes:
        if key not in self.files:
            raise StoredObjectMissingError(key)
        return self.files[key]

    def delete_folder(self, folder: str) -> None:
        for key in [key for key in self.files if key.split("/", 1)[0] == folder]:
            del self.files[key]

    def folder_exists(self, folder: str) -> bool:
        return any(key.split("/", 1)[0] == folder for key in self.files)


class MemorySeenRowsStore:
    @contextmanager
    def open(self) -> Iterator[SeenRows]:
        yield InMemorySeenRows()


@dataclass
class MemoryDatabase:
    users: dict[UUID, User] = field(default_factory=dict)
    sessions: dict[str, AuthSession] = field(default_factory=dict)
    workspaces: dict[UUID, Workspace] = field(default_factory=dict)
    memberships: dict[UUID, Membership] = field(default_factory=dict)  # clé : user_id
    joined_at: dict[UUID, datetime] = field(default_factory=dict)
    jobs: dict[UUID, CsvJob] = field(default_factory=dict)
    profiles: dict[UUID, CleaningProfile] = field(default_factory=dict)
    profile_versions: dict[tuple[UUID, int], ProfileVersion] = field(default_factory=dict)


class MemoryUserRepository:
    def __init__(self, db: MemoryDatabase) -> None:
        self._db = db

    def add(self, user: User) -> None:
        self._db.users[user.id] = replace(user)

    def get(self, user_id: UUID) -> User | None:
        user = self._db.users.get(user_id)
        return replace(user) if user is not None else None

    def get_by_email(self, email: Email) -> User | None:
        for user in self._db.users.values():
            if user.email == email:
                return replace(user)
        return None


class MemorySessionRepository:
    def __init__(self, db: MemoryDatabase) -> None:
        self._db = db

    def add(self, auth_session: AuthSession) -> None:
        self._db.sessions[auth_session.id] = auth_session

    def get(self, session_id: str) -> AuthSession | None:
        return self._db.sessions.get(session_id)

    def delete(self, session_id: str) -> None:
        self._db.sessions.pop(session_id, None)


class MemoryWorkspaceRepository:
    def __init__(self, db: MemoryDatabase) -> None:
        self._db = db

    def add(self, workspace: Workspace) -> None:
        self._db.workspaces[workspace.id] = replace(workspace)

    def get(self, workspace_id: UUID) -> Workspace | None:
        workspace = self._db.workspaces.get(workspace_id)
        return replace(workspace) if workspace is not None else None

    def save(self, workspace: Workspace) -> None:
        self._db.workspaces[workspace.id] = replace(workspace)

    def get_membership(self, user_id: UUID) -> Membership | None:
        return self._db.memberships.get(user_id)

    def add_membership(self, membership: Membership, *, joined_at: datetime) -> None:
        if membership.user_id in self._db.memberships:
            raise DomainError(ErrorKind.CONFLICT, "CONFLICT", "Appartenance déjà existante.")
        self._db.memberships[membership.user_id] = membership
        self._db.joined_at[membership.user_id] = joined_at

    def remove_membership(self, workspace_id: UUID, user_id: UUID) -> None:
        membership = self._db.memberships.get(user_id)
        if membership is not None and membership.workspace_id == workspace_id:
            del self._db.memberships[user_id]

    def count_admins(self, workspace_id: UUID) -> int:
        return sum(
            1
            for membership in self._db.memberships.values()
            if membership.workspace_id == workspace_id and membership.is_admin
        )

    def list_members(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[WorkspaceMember], int]:
        members = [
            WorkspaceMember(
                user_id=membership.user_id,
                email=self._db.users[membership.user_id].email,
                role=membership.role,
                joined_at=self._db.joined_at[membership.user_id],
            )
            for membership in self._db.memberships.values()
            if membership.workspace_id == workspace_id
        ]
        members.sort(key=lambda member: (member.joined_at, member.email.value))
        return members[offset : offset + limit], len(members)


class MemoryJobRepository:
    def __init__(self, db: MemoryDatabase) -> None:
        self._db = db

    def add(self, job: CsvJob) -> None:
        self._db.jobs[job.id] = replace(job)

    def save(self, job: CsvJob) -> None:
        if job.id not in self._db.jobs:
            raise LookupError(f"Job inconnu : {job.id}")
        self._db.jobs[job.id] = replace(job)

    def find_visible(self, job_id: UUID, workspace_id: UUID, now: datetime) -> CsvJob | None:
        job = self._db.jobs.get(job_id)
        if job is None or job.workspace_id != workspace_id or job.expires_at <= now:
            return None
        return replace(job)

    def find_visible_for_update(
        self, job_id: UUID, workspace_id: UUID, now: datetime
    ) -> CsvJob | None:
        return self.find_visible(job_id, workspace_id, now)

    def get_for_update(self, job_id: UUID) -> CsvJob | None:
        job = self._db.jobs.get(job_id)
        return replace(job) if job is not None else None

    def list_visible(
        self,
        workspace_id: UUID,
        now: datetime,
        *,
        status: JobStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[list[CsvJob], int]:
        jobs = [
            job
            for job in self._db.jobs.values()
            if job.workspace_id == workspace_id
            and job.expires_at > now
            and (status is None or job.status is status)
        ]
        jobs.sort(key=lambda job: job.created_at, reverse=True)
        return [replace(job) for job in jobs[offset : offset + limit]], len(jobs)

    def claim_next(self, now: datetime, *, lease: timedelta) -> CsvJob | None:
        candidates = sorted(
            (job for job in self._db.jobs.values() if job.is_claimable_at(now, lease=lease)),
            key=lambda job: job.created_at,
        )
        return replace(candidates[0]) if candidates else None

    def list_purgeable(self, now: datetime, *, lease: timedelta, limit: int) -> list[CsvJob]:
        candidates = sorted(
            (
                job
                for job in self._db.jobs.values()
                if job.expires_at <= now and _lease_free(job, now, lease)
            ),
            key=lambda job: job.expires_at,
        )
        return [replace(job) for job in candidates[:limit]]

    def delete(self, job_id: UUID) -> None:
        self._db.jobs.pop(job_id, None)


def _lease_free(job: CsvJob, now: datetime, lease: timedelta) -> bool:
    if job.status is not JobStatus.PROCESSING:
        return True
    return job.locked_at is None or job.locked_at <= now - lease


class MemoryCleaningProfileRepository:
    def __init__(self, db: MemoryDatabase, users: MemoryUserRepository) -> None:
        self._db = db
        self._users = users

    def add(self, profile: CleaningProfile) -> None:
        self._db.profiles[profile.id] = replace(profile)
        self._db.profile_versions[(profile.id, profile.current.number)] = profile.current

    def get(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None:
        profile = self._db.profiles.get(profile_id)
        if profile is None or profile.workspace_id != workspace_id:
            return None
        return replace(profile)

    def get_for_update(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None:
        return self.get(profile_id, workspace_id)

    def find_by_name(self, workspace_id: UUID, name: str) -> CleaningProfile | None:
        for profile in self._db.profiles.values():
            if profile.workspace_id == workspace_id and profile.name.value == name:
                return replace(profile)
        return None

    def save(self, profile: CleaningProfile, *, new_version: bool) -> None:
        if profile.id not in self._db.profiles:
            raise LookupError(f"Profil inconnu : {profile.id}")
        self._db.profiles[profile.id] = replace(profile)
        if new_version:
            self._db.profile_versions[(profile.id, profile.current.number)] = profile.current

    def get_version(self, profile_id: UUID, number: int) -> ProfileVersion | None:
        return self._db.profile_versions.get((profile_id, number))

    def list_profiles(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[CleaningProfile], int]:
        profiles = sorted(
            (p for p in self._db.profiles.values() if p.workspace_id == workspace_id),
            key=lambda profile: profile.name.value,
        )
        return [replace(p) for p in profiles[offset : offset + limit]], len(profiles)

    def list_versions(
        self, profile_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[ProfileVersionEntry], int]:
        versions = sorted(
            (v for (pid, _), v in self._db.profile_versions.items() if pid == profile_id),
            key=lambda version: version.number,
            reverse=True,
        )
        entries = []
        for version in versions[offset : offset + limit]:
            author = self._db.users[version.changed_by]
            entries.append(
                ProfileVersionEntry(version=version, changed_by_email=author.email.value)
            )
        return entries, len(versions)

    def delete(self, profile_id: UUID) -> None:
        self._db.profiles.pop(profile_id, None)
        for key in [key for key in self._db.profile_versions if key[0] == profile_id]:
            del self._db.profile_versions[key]
        for job in self._db.jobs.values():
            if job.rules_source is not None and job.rules_source.profile_id == profile_id:
                job.rules_source = replace(job.rules_source, profile_id=None)


class MemoryUnitOfWork:
    def __init__(self, db: MemoryDatabase) -> None:
        self._db = db
        self.users = MemoryUserRepository(db)
        self.sessions = MemorySessionRepository(db)
        self.workspaces = MemoryWorkspaceRepository(db)
        self.jobs = MemoryJobRepository(db)
        self.profiles = MemoryCleaningProfileRepository(db, self.users)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None

    def commit(self) -> None:
        return None


def memory_uow_factory(db: MemoryDatabase) -> MemoryUnitOfWork:
    return MemoryUnitOfWork(db)
