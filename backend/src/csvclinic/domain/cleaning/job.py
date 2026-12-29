"""Agrégat CsvJob : cycle de vie d'un fichier, de l'import à la purge.

Transitions autorisées :
    UPLOADED --queue--> QUEUED --claim--> PROCESSING --complete--> COMPLETED
                           ^                  |
                           |                  +--fail--> FAILED
                           +--requeue---------+ (tentatives restantes)
Une réservation expirée (bail) permet la reprise après crash, dans la limite de `max_attempts`.
La progression (lignes traitées) est enregistrée morceau par morceau pendant le traitement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from csvclinic.domain.cleaning.csv_format import InputProfile
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import RulesSource
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.errors import DomainError, ErrorKind, invalid_state
from csvclinic.domain.workspace.value_objects import RetentionPolicy

_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_EXPORT_STEM = 100


class JobStatus(StrEnum):
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class JobFailure:
    code: str
    message: str


@dataclass
class CsvJob:
    id: UUID
    workspace_id: UUID
    created_by: UUID
    original_filename: str
    input_key: str
    input_size_bytes: int
    input_sha256: str
    profile: InputProfile
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    status: JobStatus = JobStatus.UPLOADED
    options: CleaningOptions | None = None
    rules_source: RulesSource | None = None
    output_key: str | None = None
    report: CleaningReport | None = None
    failure: JobFailure | None = None
    attempts: int = 0
    locked_at: datetime | None = None
    processed_rows: int = 0

    @classmethod
    def upload(
        cls,
        *,
        job_id: UUID,
        workspace_id: UUID,
        created_by: UUID,
        original_filename: str,
        input_key: str,
        input_size_bytes: int,
        input_sha256: str,
        profile: InputProfile,
        now: datetime,
        retention: RetentionPolicy,
    ) -> CsvJob:
        return cls(
            id=job_id,
            workspace_id=workspace_id,
            created_by=created_by,
            original_filename=original_filename,
            input_key=input_key,
            input_size_bytes=input_size_bytes,
            input_sha256=input_sha256,
            profile=profile,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(hours=retention.hours),
        )

    @property
    def export_filename(self) -> str:
        stem = self.original_filename.rsplit(".", 1)[0]
        safe_stem = _UNSAFE_FILENAME_CHARS.sub("_", stem).strip("._")[:_MAX_EXPORT_STEM]
        return f"{safe_stem or 'fichier'}-clean.csv"

    def is_expired_at(self, now: datetime) -> bool:
        return now >= self.expires_at

    def effective_has_header(self) -> bool:
        if self.options is not None and self.options.has_header is not None:
            return self.options.has_header
        return self.profile.has_header

    def queue(
        self,
        options: CleaningOptions,
        now: datetime,
        rules_source: RulesSource | None = None,
    ) -> None:
        if self.status is not JobStatus.UPLOADED:
            raise invalid_state()
        self.options = options
        self.rules_source = rules_source
        self.status = JobStatus.QUEUED
        self.updated_at = now

    def is_claimable_at(self, now: datetime, *, lease: timedelta) -> bool:
        if self.is_expired_at(now):
            return False
        if self.status is JobStatus.QUEUED:
            return True
        return (
            self.status is JobStatus.PROCESSING
            and self.locked_at is not None
            and self.locked_at + lease <= now
        )

    def claim(self, now: datetime, *, lease: timedelta, max_attempts: int) -> bool:
        """Réserve le job pour un worker. Retourne False si les tentatives sont épuisées."""
        if not self.is_claimable_at(now, lease=lease):
            raise invalid_state()
        if self.attempts >= max_attempts:
            self.fail(
                JobFailure("MAX_ATTEMPTS_EXCEEDED", "Nombre maximal de tentatives atteint."), now
            )
            return False
        self.status = JobStatus.PROCESSING
        self.locked_at = now
        self.attempts += 1
        self.processed_rows = 0
        self.updated_at = now
        return True

    def owns_attempt(self, attempt: int) -> bool:
        """Fencing : seul le worker dont la réservation est encore la bonne peut finaliser."""
        return self.status is JobStatus.PROCESSING and self.attempts == attempt

    def record_progress(self, rows: int, now: datetime) -> None:
        self._ensure_processing()
        self.processed_rows = max(self.processed_rows, rows)
        self.updated_at = now

    def complete(self, output_key: str, report: CleaningReport, now: datetime) -> None:
        self._ensure_processing()
        self.status = JobStatus.COMPLETED
        self.output_key = output_key
        self.report = report
        self.failure = None
        self.locked_at = None
        self.processed_rows = report.rows_in
        self.updated_at = now

    def fail(self, failure: JobFailure, now: datetime) -> None:
        if self.status not in (JobStatus.QUEUED, JobStatus.PROCESSING):
            raise invalid_state()
        self.status = JobStatus.FAILED
        self.failure = failure
        self.locked_at = None
        self.updated_at = now

    def requeue_or_fail(self, failure: JobFailure, now: datetime, *, max_attempts: int) -> None:
        """Après une erreur inattendue : nouvelle tentative si le budget le permet."""
        self._ensure_processing()
        if self.attempts < max_attempts:
            self.status = JobStatus.QUEUED
            self.locked_at = None
            self.updated_at = now
            return
        self.fail(failure, now)

    def ensure_deletable(self, now: datetime, *, lease: timedelta) -> None:
        if (
            self.status is JobStatus.PROCESSING
            and self.locked_at is not None
            and self.locked_at + lease > now
        ):
            raise DomainError(
                ErrorKind.CONFLICT, "JOB_LOCKED", "Un traitement est en cours sur ce fichier."
            )

    def ensure_downloadable(self) -> str:
        """Retourne la clé du fichier nettoyé, si le job est terminé avec succès."""
        if self.status is not JobStatus.COMPLETED or self.output_key is None:
            raise DomainError(
                ErrorKind.CONFLICT,
                "JOB_NOT_READY",
                "Le fichier nettoyé n'est pas encore disponible.",
            )
        return self.output_key

    def _ensure_processing(self) -> None:
        if self.status is not JobStatus.PROCESSING:
            raise invalid_state()
