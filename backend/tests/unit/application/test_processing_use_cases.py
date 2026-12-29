"""Worker et purge : traitement par morceaux, erreurs lisibles (CA-03), reprise, purge."""

from __future__ import annotations

import io
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any, BinaryIO

import pytest

from csvclinic.application.access import Principal
from csvclinic.application.ports import StorageError
from csvclinic.domain.cleaning.job import JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.table import Row
from csvclinic.infrastructure.csv_codec import PandasTableCodec
from tests.fakes import MemoryStorage
from tests.unit.application.stack import Stack

Fixture = Callable[[str], bytes]


class CrashingCodec(PandasTableCodec):
    """Le processus meurt pendant le traitement : aucune exception ordinaire ne le rattrape."""

    def iter_chunks(
        self, source: BinaryIO, *, delimiter: str, chunk_rows: int
    ) -> Iterator[list[Row]]:
        raise KeyboardInterrupt
        yield  # pragma: no cover - rend la fonction génératrice


class FailingOnceOutputStorage(MemoryStorage):
    """Une écriture de sortie échoue une seule fois : erreur inattendue, donc nouvelle tentative."""

    def __init__(self) -> None:
        super().__init__()
        self.failures_left = 1

    @contextmanager
    def open_write(self, key: str) -> Iterator[BinaryIO]:
        if key.endswith("/output.csv") and self.failures_left:
            self.failures_left -= 1
            raise RuntimeError("erreur d'écriture simulée")
        with super().open_write(key) as handle:
            yield handle


class DeletingCodec(PandasTableCodec):
    """L'utilisateur supprime le job pendant qu'il est traité."""

    def __init__(self, stack: Stack) -> None:
        self._stack = stack

    def iter_chunks(
        self, source: BinaryIO, *, delimiter: str, chunk_rows: int
    ) -> Iterator[list[Row]]:
        self._stack.db.jobs.clear()
        yield from super().iter_chunks(source, delimiter=delimiter, chunk_rows=chunk_rows)


class StorageFailingOnDelete(MemoryStorage):
    def __init__(self, failing_folder: str) -> None:
        super().__init__()
        self.failing_folder = failing_folder

    def delete_folder(self, folder: str) -> None:
        if folder == self.failing_folder:
            raise StorageError("disque indisponible")
        super().delete_folder(folder)


def queue(stack: Stack, principal: Principal, data: bytes, name: str = "clients.csv") -> Any:
    job = stack.upload_csv().execute(principal, original_filename=name, source=io.BytesIO(data))
    stack.run_csv_job().execute(principal, job_id=job.id, options=CleaningOptions())
    return job


def queued_upload(stack: Stack, data: bytes, name: str = "clients.csv") -> Any:
    return queue(stack, stack.principal_for(stack.sign_up()), data, name)


def test_the_worker_completes_a_job_and_writes_the_cleaned_export(load_fixture: Fixture) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("bom_utf8.csv"))

    assert stack.process_next_job().execute() is True

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.COMPLETED
    assert stored.report is not None
    assert stored.report.rows_in == 4
    assert stored.report.rows_out == 3
    assert stored.report.duplicates_removed == 1  # CA-01, doublon à cheval sur deux morceaux
    assert stored.report.cells_modified == 4
    assert stored.processed_rows == 4
    exported = stack.storage.read_bytes(f"{job.id}/output.csv")
    assert exported == (
        b"\xef\xbb\xbfnom,ville,montant,statut\n"
        b"Alice,Paris,10,actif\n"
        b"Bob,Lyon,,\n"
        b"Claire,Nice,,actif\n"
    )


def test_formula_cells_are_neutralized_in_the_export(load_fixture: Fixture) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("dangerous_cells.csv"))

    stack.process_next_job().execute()

    report = stack.db.jobs[job.id].report
    assert report is not None
    assert report.formula_escaped_cells == 4
    exported = stack.storage.read_bytes(f"{job.id}/output.csv").decode("utf-8-sig")
    assert "'=cmd,'+1" in exported
    assert "'-5,'@SUM" in exported


def test_a_malformed_csv_fails_with_a_readable_error_and_the_worker_keeps_going(  # CA-03
    load_fixture: Fixture,
) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("malformed.csv"))

    assert stack.process_next_job().execute() is True

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.FAILED
    assert stored.failure is not None
    assert stored.failure.code == "MALFORMED_CSV"
    assert "Ligne 3" in stored.failure.message  # la ligne « 4,5 » a deux champs au lieu de trois
    assert stack.process_next_job().execute() is False


def test_a_wrong_delimiter_fails_with_a_readable_error(load_fixture: Fixture) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("wrong_delimiter.csv"))

    stack.process_next_job().execute()

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.FAILED
    assert stored.failure is not None
    assert "Ligne 2" in stored.failure.message


def test_a_semicolon_file_is_cleaned_and_exported_with_its_delimiter(
    load_fixture: Fixture,
) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("semicolon.csv"), name="semicolon.csv")

    assert stack.process_next_job().execute() is True

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.COMPLETED
    assert stored.report is not None
    assert stored.report.rows_in == 2
    assert stored.report.rows_out == 2
    exported = stack.storage.read_bytes(f"{job.id}/output.csv")
    assert exported == b"\xef\xbb\xbfid;nom;score\n1;Dupont;12,5\n2;Martin;7\n"


def test_exact_duplicates_are_removed_and_the_first_occurrence_is_kept(  # CA-01
    load_fixture: Fixture,
) -> None:
    stack = Stack()
    job = queued_upload(stack, load_fixture("exact_duplicates.csv"))

    assert stack.process_next_job().execute() is True

    stored = stack.db.jobs[job.id]
    assert stored.report is not None
    assert stored.report.rows_in == 3
    assert stored.report.rows_out == 2
    assert stored.report.duplicates_removed == 1
    exported = stack.storage.read_bytes(f"{job.id}/output.csv")
    assert exported == b"\xef\xbb\xbfref,label\nA1,Premier\nB2,Second\n"


def test_an_empty_queue_is_reported_as_nothing_to_do() -> None:
    assert Stack().process_next_job().execute() is False


def test_a_source_file_modified_after_import_is_refused() -> None:
    stack = Stack()
    job = queued_upload(stack, b"nom\nAlice\n")
    stack.storage.files[job.input_key] = b"nom\nMallory\n"

    stack.process_next_job().execute()

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.FAILED
    assert stored.failure is not None
    assert stored.failure.code == "INTEGRITY_MISMATCH"


def test_an_unexpected_error_puts_the_job_back_in_the_queue_for_another_attempt() -> None:
    stack = Stack()
    stack.storage = FailingOnceOutputStorage()
    job = queued_upload(stack, b"nom\nAlice\n")

    stack.process_next_job().execute()
    assert stack.db.jobs[job.id].status is JobStatus.QUEUED

    stack.process_next_job().execute()
    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.COMPLETED
    assert stored.attempts == 2


def test_a_crashed_worker_releases_its_job_when_the_lease_expires() -> None:
    stack = Stack()
    job = queued_upload(stack, b"nom\nAlice\n")

    with pytest.raises(KeyboardInterrupt):
        stack.process_next_job(CrashingCodec()).execute()
    assert stack.db.jobs[job.id].status is JobStatus.PROCESSING

    stack.clock.advance(stack.lease)
    assert stack.process_next_job().execute() is True

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.COMPLETED
    assert stored.attempts == 2


def test_repeated_crashes_end_in_a_failure_once_attempts_are_exhausted() -> None:
    stack = Stack(max_attempts=2)
    job = queued_upload(stack, b"nom\nAlice\n")

    with pytest.raises(KeyboardInterrupt):
        stack.process_next_job(CrashingCodec()).execute()
    stack.clock.advance(stack.lease)
    with pytest.raises(KeyboardInterrupt):
        stack.process_next_job(CrashingCodec()).execute()
    stack.clock.advance(stack.lease)

    assert stack.process_next_job().execute() is True
    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.FAILED
    assert stored.failure is not None
    assert stored.failure.code == "MAX_ATTEMPTS_EXCEEDED"


def test_a_job_deleted_during_processing_leaves_no_orphan_file() -> None:
    stack = Stack()
    queued_upload(stack, b"nom\nAlice\n")

    stack.process_next_job(DeletingCodec(stack)).execute()

    assert stack.storage.files == {}


def test_the_purge_removes_expired_files_and_rows() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    queue(stack, admin, b"nom\nAlice\n")
    queue(stack, admin, b"nom\nBob\n", name="second.csv")
    stack.clock.advance(timedelta(hours=24))

    assert stack.purge_expired_jobs().execute() == 2

    assert stack.db.jobs == {}
    assert stack.storage.files == {}
    assert stack.purge_expired_jobs().execute() == 0


def test_the_purge_keeps_a_job_still_under_an_active_lease() -> None:
    stack = Stack()
    job = queued_upload(stack, b"nom\nAlice\n")
    stack.clock.advance(timedelta(hours=23, minutes=59))
    with pytest.raises(KeyboardInterrupt):
        stack.process_next_job(CrashingCodec()).execute()

    stack.clock.advance(timedelta(minutes=2))  # expiré, mais le bail court encore
    assert stack.purge_expired_jobs().execute() == 0
    assert job.id in stack.db.jobs

    stack.clock.advance(timedelta(minutes=5))  # bail expiré : la purge reprend ses droits
    assert stack.purge_expired_jobs().execute() == 1


def test_the_purge_carries_on_when_one_folder_cannot_be_removed() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    stuck = queue(stack, admin, b"nom\nAlice\n")
    queue(stack, admin, b"nom\nBob\n", name="second.csv")
    stack.clock.advance(timedelta(hours=24))
    storage = StorageFailingOnDelete(failing_folder=str(stuck.id))

    assert stack.purge_expired_jobs(storage).execute() == 1

    assert stuck.id in stack.db.jobs
    assert len(stack.db.jobs) == 1
