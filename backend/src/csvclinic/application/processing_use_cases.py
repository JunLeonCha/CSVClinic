"""Use cases de traitement : boucle du worker en flux (réservation, morceaux, fin) et purge."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from csvclinic.application.policies import ProcessingPolicy
from csvclinic.application.ports import (
    Clock,
    FileStorage,
    SeenRowsStore,
    StorageError,
    StoredObjectMissingError,
    TableCodec,
    UnitOfWorkFactory,
)
from csvclinic.application.storage_layout import folder_for, output_key_for
from csvclinic.domain.cleaning.job import CsvJob, JobFailure
from csvclinic.domain.cleaning.pipeline import StreamingCleaner
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.errors import DomainError, ErrorKind, invalid_state

logger = logging.getLogger(__name__)

_UNEXPECTED_FAILURE = JobFailure(
    "INTERNAL_ERROR", "Erreur interne pendant le traitement. Une nouvelle tentative est prévue."
)
Settle = Callable[[CsvJob, datetime], None]


class LeaseLostError(Exception):
    """La réservation n'est plus la nôtre (job supprimé ou repris) : on s'arrête sans finaliser."""


class ProcessNextCsvJob:
    """Traite au plus un job, par morceaux. Après un crash, le bail expire et le job repart."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        storage: FileStorage,
        codec: TableCodec,
        seen_rows: SeenRowsStore,
        clock: Clock,
        policy: ProcessingPolicy,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage
        self._codec = codec
        self._seen_rows = seen_rows
        self._clock = clock
        self._policy = policy

    def execute(self) -> bool:
        """Retourne False quand aucun job n'est à traiter."""
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.claim_next(now, lease=self._policy.lease)
            if job is None:
                return False
            claimed = job.claim(
                now, lease=self._policy.lease, max_attempts=self._policy.max_attempts
            )
            uow.jobs.save(job)
            uow.commit()
        if not claimed:
            logger.warning("job.attempts_exhausted", extra={"job_id": str(job.id)})
            return True

        attempt = job.attempts
        logger.info("job.started", extra={"job_id": str(job.id), "attempt": attempt})
        try:
            output_key, report = self._transform(job, attempt)
        except LeaseLostError:
            logger.warning("job.lease_lost", extra={"job_id": str(job.id), "attempt": attempt})
            self._release_orphans(job.id)
            return True
        except DomainError as error:
            failure = JobFailure(error.code, error.message)
            self._settle(job.id, attempt, lambda target, moment: target.fail(failure, moment))
            logger.info("job.failed", extra={"job_id": str(job.id), "code": error.code})
        except Exception:
            logger.exception("job.unexpected_error", extra={"job_id": str(job.id)})
            self._settle(
                job.id,
                attempt,
                lambda target, moment: target.requeue_or_fail(
                    _UNEXPECTED_FAILURE, moment, max_attempts=self._policy.max_attempts
                ),
            )
        else:
            self._settle(
                job.id,
                attempt,
                lambda target, moment: target.complete(output_key, report, moment),
                output_key=output_key,
            )
            logger.info(
                "job.completed",
                extra={"job_id": str(job.id), "attempt": attempt, "rows": report.rows_in},
            )
        return True

    def _transform(self, job: CsvJob, attempt: int) -> tuple[str, CleaningReport]:
        self._verify_source(job)
        if job.options is None:
            raise invalid_state()
        options = job.options
        output_key = output_key_for(job.id)
        delimiter = job.profile.delimiter
        has_header = job.effective_has_header()
        with (
            self._seen_rows.open() as seen,
            self._storage.open_read(job.input_key) as source,
            self._storage.open_write(output_key) as sink,
        ):
            cleaner = StreamingCleaner(options, max_rows=self._policy.max_rows, seen=seen)
            sink.write(self._codec.begin_output())
            for index, chunk in enumerate(
                self._codec.iter_chunks(
                    source, delimiter=delimiter, chunk_rows=self._policy.chunk_rows
                )
            ):
                if index == 0 and has_header and chunk:
                    sink.write(
                        self._codec.encode_rows(
                            [cleaner.clean_headers(chunk[0])], delimiter=delimiter
                        )
                    )
                    chunk = chunk[1:]
                rows = cleaner.clean_rows(chunk)
                if rows:
                    sink.write(self._codec.encode_rows(rows, delimiter=delimiter))
                self._record_progress(job.id, attempt, cleaner.report.rows_in)
            return output_key, cleaner.report

    def _verify_source(self, job: CsvJob) -> None:
        """CV-06 : le fichier traité doit être exactement celui qui a été importé."""
        try:
            actual = self._storage.sha256(job.input_key)
        except StoredObjectMissingError as error:
            raise DomainError(
                ErrorKind.NOT_FOUND, "INPUT_NOT_FOUND", "Le fichier source est introuvable."
            ) from error
        if actual != job.input_sha256:
            raise DomainError(
                ErrorKind.VALIDATION,
                "INTEGRITY_MISMATCH",
                "Le fichier source a été modifié après l'import.",
            )

    def _release_orphans(self, job_id: UUID) -> None:
        """Job supprimé pendant le traitement : son dossier de fichiers ne doit pas survivre."""
        with self._uow_factory() as uow:
            if uow.jobs.get_for_update(job_id) is None:
                self._storage.delete_folder(folder_for(job_id))

    def _record_progress(self, job_id: UUID, attempt: int, rows: int) -> None:
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.get_for_update(job_id)
            if job is None or not job.owns_attempt(attempt):
                raise LeaseLostError()
            job.record_progress(rows, now)
            uow.jobs.save(job)
            uow.commit()

    def _settle(
        self,
        job_id: UUID,
        attempt: int,
        settle: Settle,
        *,
        output_key: str | None = None,
    ) -> None:
        """Finalise le résultat si la réservation est toujours la bonne (fencing par tentative)."""
        now = self._clock.now()
        with self._uow_factory() as uow:
            job = uow.jobs.get_for_update(job_id)
            if job is not None and job.owns_attempt(attempt):
                settle(job, now)
                uow.jobs.save(job)
                uow.commit()
                return
            deleted = job is None
        if deleted and output_key is not None:
            # Job supprimé pendant le traitement : on ne laisse pas de sortie orpheline.
            self._storage.delete_folder(folder_for(job_id))
        logger.warning(
            "job.result_discarded",
            extra={"job_id": str(job_id), "attempt": attempt, "deleted": deleted},
        )


class PurgeExpiredJobs:
    """Supprime fichiers puis lignes des jobs expirés (CV-07). Idempotent, par lots."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        storage: FileStorage,
        clock: Clock,
        policy: ProcessingPolicy,
        batch_size: int = 100,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage
        self._clock = clock
        self._policy = policy
        self._batch_size = batch_size

    def execute(self) -> int:
        total = 0
        while True:
            now = self._clock.now()
            with self._uow_factory() as uow:
                candidates = uow.jobs.list_purgeable(
                    now, lease=self._policy.lease, limit=self._batch_size
                )
                purged = 0
                for job in candidates:
                    try:
                        self._storage.delete_folder(folder_for(job.id))
                    except StorageError:
                        logger.exception("purge.storage_failed", extra={"job_id": str(job.id)})
                        continue
                    uow.jobs.delete(job.id)
                    purged += 1
                uow.commit()
            total += purged
            # Un lot sans progrès (stockage en échec) arrête la boucle ; reprise au passage suivant.
            if purged == 0 or len(candidates) < self._batch_size:
                logger.info("purge.completed", extra={"purged": total})
                return total
