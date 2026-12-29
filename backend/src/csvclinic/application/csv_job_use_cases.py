"""Use cases des jobs CSV côté utilisateur : import en flux, aperçu, lancement, export."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import IO
from uuid import UUID

from csvclinic.application.access import Principal
from csvclinic.application.policies import ProcessingPolicy, UploadPolicy
from csvclinic.application.ports import (
    Clock,
    FileStorage,
    IdGenerator,
    RateLimiter,
    StoredObjectMissingError,
    TableCodec,
    UnitOfWork,
    UnitOfWorkFactory,
)
from csvclinic.application.storage_layout import folder_for, input_key_for
from csvclinic.domain.cleaning.csv_format import InputProfile, UploadScanner, detect_profile
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import RulesSource
from csvclinic.domain.cleaning.table import Row
from csvclinic.domain.errors import DomainError, ErrorKind

PREVIEW_ROWS = 20  # TECHNICAL_SPEC : aperçu limité à 20 lignes
_BLOCK_BYTES = 1024 * 1024
_COUNT_CHUNK_ROWS = 20_000
_UPLOAD_WINDOW = timedelta(hours=1)


def _job_not_found() -> DomainError:
    return DomainError(ErrorKind.NOT_FOUND, "JOB_NOT_FOUND", "Fichier introuvable.")


@dataclass(frozen=True)
class CsvPreview:
    columns: tuple[str, ...]
    rows: tuple[Row, ...]
    delimiter: str
    has_header: bool
    row_count: int | None


@dataclass(frozen=True)
class DownloadedFile:
    filename: str
    size: int
    chunks: Iterator[bytes]


class UploadCsv:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        storage: FileStorage,
        codec: TableCodec,
        ids: IdGenerator,
        clock: Clock,
        rate_limiter: RateLimiter,
        policy: UploadPolicy,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage
        self._codec = codec
        self._ids = ids
        self._clock = clock
        self._rate_limiter = rate_limiter
        self._policy = policy

    def execute(self, principal: Principal, *, original_filename: str, source: IO[bytes]) -> CsvJob:
        membership = principal.require_membership()
        self._rate_limiter.hit(
            f"upload:{principal.user_id}",
            limit=self._policy.upload_rate_limit,
            window=_UPLOAD_WINDOW,
        )
        if not original_filename.lower().endswith(".csv"):
            raise DomainError(
                ErrorKind.VALIDATION,
                "INVALID_EXTENSION",
                "Seuls les fichiers .csv sont acceptés.",
                field="file",
            )
        job_id = self._ids.new_id()
        input_key = input_key_for(job_id)
        try:
            size, digest, scanner = self._store(input_key, source)
            draft = detect_profile(scanner.sample)
            profile = InputProfile(
                delimiter=draft.delimiter,
                has_header=draft.has_header,
                column_count=draft.column_count,
                row_count=self._count_rows(
                    input_key, delimiter=draft.delimiter, has_header=draft.has_header
                ),
            )
            return self._register(
                principal,
                membership.workspace_id,
                job_id=job_id,
                input_key=input_key,
                original_filename=original_filename,
                size=size,
                digest=digest,
                profile=profile,
            )
        except BaseException:
            # Rien ne doit subsister d'un import refusé ou interrompu.
            self._storage.delete_folder(folder_for(job_id))
            raise

    def _store(self, key: str, source: IO[bytes]) -> tuple[int, str, UploadScanner]:
        """Copie le fichier par blocs en le contrôlant au passage : taille, encodage, contenu."""
        scanner = UploadScanner()
        digest = hashlib.sha256()
        size = 0
        with self._storage.open_write(key) as sink:
            while block := source.read(_BLOCK_BYTES):
                size += len(block)
                if size > self._policy.max_bytes:
                    raise DomainError(
                        ErrorKind.PAYLOAD_TOO_LARGE,
                        "FILE_TOO_LARGE",
                        "Le fichier dépasse la limite de "
                        f"{self._policy.max_bytes // (1024 * 1024)} Mo.",
                        field="file",
                    )
                scanner.feed(block)
                digest.update(block)
                sink.write(block)
            scanner.finish()
        return size, digest.hexdigest(), scanner

    def _count_rows(self, key: str, *, delimiter: str, has_header: bool) -> int | None:
        """Compte les lignes de données en flux. None si le fichier est mal formé (CA-03)."""
        header_rows = 1 if has_header else 0
        records = 0
        try:
            with self._storage.open_read(key) as source:
                for chunk in self._codec.iter_chunks(
                    source, delimiter=delimiter, chunk_rows=_COUNT_CHUNK_ROWS
                ):
                    records += len(chunk)
                    if records - header_rows > self._policy.max_rows:
                        raise DomainError(
                            ErrorKind.PAYLOAD_TOO_LARGE,
                            "ROW_LIMIT_EXCEEDED",
                            f"Le fichier dépasse {self._policy.max_rows} lignes de données.",
                        )
        except DomainError as error:
            if error.code == "MALFORMED_CSV":
                return None
            raise
        return records - header_rows

    def _register(
        self,
        principal: Principal,
        workspace_id: UUID,
        *,
        job_id: UUID,
        input_key: str,
        original_filename: str,
        size: int,
        digest: str,
        profile: InputProfile,
    ) -> CsvJob:
        now = self._clock.now()
        with self._uow_factory() as uow:
            workspace = uow.workspaces.get(workspace_id)
            if workspace is None:
                raise _job_not_found()
            job = CsvJob.upload(
                job_id=job_id,
                workspace_id=workspace_id,
                created_by=principal.user_id,
                original_filename=original_filename,
                input_key=input_key,
                input_size_bytes=size,
                input_sha256=digest,
                profile=profile,
                now=now,
                retention=workspace.retention,
            )
            uow.jobs.add(job)
            uow.commit()
        return job


class ListCsvJobs:
    def __init__(self, *, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        principal: Principal,
        *,
        status: JobStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[list[CsvJob], int]:
        if principal.membership is None:
            return [], 0
        now = self._clock.now()
        with self._uow_factory() as uow:
            return uow.jobs.list_visible(
                principal.membership.workspace_id,
                now,
                status=status,
                offset=offset,
                limit=limit,
            )


class GetCsvJob:
    def __init__(self, *, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, principal: Principal, *, job_id: UUID) -> CsvJob:
        membership = principal.membership_or_not_found()
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.find_visible(job_id, membership.workspace_id, now)
        if job is None:
            raise _job_not_found()
        return job


class PreviewCsvJob:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        storage: FileStorage,
        codec: TableCodec,
    ) -> None:
        self._get = GetCsvJob(uow_factory=uow_factory, clock=clock)
        self._storage = storage
        self._codec = codec

    def execute(self, principal: Principal, *, job_id: UUID) -> CsvPreview:
        job = self._get.execute(principal, job_id=job_id)
        has_header = job.effective_has_header()
        head = self._read_head(job)
        headers: Row | None = None
        if has_header and head:
            headers, head = head[0], head[1:]
        rows = tuple(head[:PREVIEW_ROWS])
        width = len(rows[0]) if rows else job.profile.column_count
        columns = headers or tuple(f"Colonne {index}" for index in range(1, width + 1))
        return CsvPreview(
            columns=columns,
            rows=rows,
            delimiter=job.profile.delimiter,
            has_header=has_header,
            row_count=job.profile.row_count,
        )

    def _read_head(self, job: CsvJob) -> list[Row]:
        """Lit seulement le premier morceau : l'aperçu ne charge jamais tout le fichier."""
        try:
            with self._storage.open_read(job.input_key) as source:
                return next(
                    iter(
                        self._codec.iter_chunks(
                            source,
                            delimiter=job.profile.delimiter,
                            chunk_rows=PREVIEW_ROWS + 1,
                        )
                    ),
                    [],
                )
        except StoredObjectMissingError as error:
            raise DomainError(
                ErrorKind.NOT_FOUND,
                "INPUT_NOT_FOUND",
                "Le fichier source n'est plus disponible.",
            ) from error


class RunCsvJob:
    """Fige la configuration et met le job en file. Une seule fois par job (CV-06)."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        principal: Principal,
        *,
        job_id: UUID,
        options: CleaningOptions,
        profile_id: UUID | None = None,
        profile_version: int | None = None,
    ) -> CsvJob:
        membership = principal.membership_or_not_found()
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.find_visible_for_update(job_id, membership.workspace_id, now)
            if job is None:
                raise _job_not_found()
            rules_source = _rules_source(
                uow,
                membership.workspace_id,
                options=options,
                profile_id=profile_id,
                profile_version=profile_version,
            )
            job.queue(options, now, rules_source)
            uow.jobs.save(job)
            uow.commit()
        return job


def _rules_source(
    uow: UnitOfWork,
    workspace_id: UUID,
    *,
    options: CleaningOptions,
    profile_id: UUID | None,
    profile_version: int | None,
) -> RulesSource | None:
    """Trace le profil choisi. Les règles appliquées doivent être celles de la version."""
    if profile_id is None:
        if profile_version is not None:
            raise DomainError(
                ErrorKind.VALIDATION,
                "PROFILE_REQUIRED",
                "Une version de profil exige le profil correspondant.",
                field="profileVersion",
            )
        return None
    profile = uow.profiles.get(profile_id, workspace_id)
    if profile is None:
        raise DomainError(ErrorKind.NOT_FOUND, "PROFILE_NOT_FOUND", "Profil introuvable.")
    if profile_version is None or profile_version == profile.version:
        version = profile.current
    else:
        found = uow.profiles.get_version(profile_id, profile_version)
        if found is None:
            raise DomainError(
                ErrorKind.NOT_FOUND,
                "PROFILE_VERSION_NOT_FOUND",
                "Version de profil introuvable.",
            )
        version = found
    if version.options != options:
        raise DomainError(
            ErrorKind.VALIDATION,
            "RULES_MISMATCH",
            "Les règles choisies ne correspondent pas à la version du profil.",
        )
    return RulesSource(
        profile_id=profile.id,
        profile_name=profile.name.value,
        profile_version=version.number,
    )


class DownloadCsvJob:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        storage: FileStorage,
    ) -> None:
        self._get = GetCsvJob(uow_factory=uow_factory, clock=clock)
        self._storage = storage

    def execute(self, principal: Principal, *, job_id: UUID) -> DownloadedFile:
        job = self._get.execute(principal, job_id=job_id)
        output_key = job.ensure_downloadable()
        try:
            size = self._storage.size(output_key)
        except StoredObjectMissingError as error:
            raise DomainError(
                ErrorKind.NOT_FOUND,
                "OUTPUT_NOT_FOUND",
                "Le fichier nettoyé n'est plus disponible.",
            ) from error
        return DownloadedFile(
            filename=job.export_filename,
            size=size,
            chunks=self._stream(output_key),
        )

    def _stream(self, key: str) -> Iterator[bytes]:
        with self._storage.open_read(key) as source:
            while block := source.read(_BLOCK_BYTES):
                yield block


class DeleteCsvJob:
    """Purge immédiate d'un job : fichiers puis ligne SQL. Un job en cours ne se supprime pas."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        storage: FileStorage,
        policy: ProcessingPolicy,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._storage = storage
        self._policy = policy

    def execute(self, principal: Principal, *, job_id: UUID) -> None:
        membership = principal.membership_or_not_found()
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.find_visible_for_update(job_id, membership.workspace_id, now)
            if job is None:
                raise _job_not_found()
            if not membership.can_manage(job.created_by):
                raise DomainError(
                    ErrorKind.FORBIDDEN,
                    "ACTION_NOT_ALLOWED",
                    "Seul l'administrateur ou l'auteur du fichier peut le supprimer.",
                )
            job.ensure_deletable(now, lease=self._policy.lease)
            self._storage.delete_folder(folder_for(job.id))
            uow.jobs.delete(job.id)
            uow.commit()
