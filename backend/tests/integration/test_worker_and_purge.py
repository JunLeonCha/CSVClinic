"""Worker et purge sur PostgreSQL : reprise après crash, concurrence, expiration (CA-04)."""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from datetime import timedelta
from functools import partial
from typing import BinaryIO
from uuid import UUID

import pytest
from sqlalchemy import Engine, text

from csvclinic.application.access import Principal
from csvclinic.application.policies import ProcessingPolicy
from csvclinic.application.ports import StoredObjectMissingError
from csvclinic.application.processing_use_cases import ProcessNextCsvJob
from csvclinic.application.storage_layout import output_key_for
from csvclinic.bootstrap import Container
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.table import Row
from csvclinic.domain.errors import DomainError
from csvclinic.domain.workspace.value_objects import Role
from csvclinic.infrastructure.csv_codec import PandasTableCodec
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from csvclinic.infrastructure.seen_rows import SqliteSeenRowsStore
from csvclinic.infrastructure.storage import LocalFileStorage
from tests.fakes import FakeClock

PASSWORD = "mot-de-passe-long-1"
LEASE = timedelta(seconds=60)
POLICY = ProcessingPolicy(lease=LEASE, max_attempts=3, max_rows=100_000, chunk_rows=2)
UowFactory = partial[SqlAlchemyUnitOfWork]


class CrashingCodec(PandasTableCodec):
    """Le processus meurt pendant le traitement : aucune exception ordinaire ne le rattrape."""

    def iter_chunks(
        self, source: BinaryIO, *, delimiter: str, chunk_rows: int
    ) -> Iterator[list[Row]]:
        raise KeyboardInterrupt
        yield  # pragma: no cover - rend la fonction génératrice


def sign_up(container: Container, email: str) -> UUID:
    return container.register_user.execute(email=email, password=PASSWORD).view.user.id


def principal_of(uow_factory: UowFactory, user_id: UUID) -> Principal:
    """Contexte d'appel relu depuis la base : l'appartenance peut avoir changé."""
    with uow_factory() as uow:
        return Principal(user_id=user_id, membership=uow.workspaces.get_membership(user_id))


def upload_and_queue(container: Container, principal: Principal, name: str, data: bytes) -> CsvJob:
    job = container.upload_csv.execute(principal, original_filename=name, source=io.BytesIO(data))
    container.run_csv_job.execute(principal, job_id=job.id, options=CleaningOptions())
    return job


def worker(
    uow_factory: UowFactory,
    storage: LocalFileStorage,
    clock: FakeClock,
    codec: PandasTableCodec | None = None,
) -> ProcessNextCsvJob:
    return ProcessNextCsvJob(
        uow_factory=uow_factory,
        storage=storage,
        codec=codec or PandasTableCodec(),
        seen_rows=SqliteSeenRowsStore(),
        clock=clock,
        policy=POLICY,
    )


def test_a_crashed_worker_leaves_a_job_that_is_reclaimed_after_the_lease(
    container: Container,
    uow_factory: UowFactory,
    storage: LocalFileStorage,
    clock: FakeClock,
) -> None:
    principal = principal_of(uow_factory, sign_up(container, "alice@example.com"))
    job = upload_and_queue(container, principal, "a.csv", b"nom\nAlice\n")

    with pytest.raises(KeyboardInterrupt):
        worker(uow_factory, storage, clock, CrashingCodec()).execute()
    clock.advance(LEASE)

    assert worker(uow_factory, storage, clock).execute() is True
    stored = container.get_csv_job.execute(principal, job_id=job.id)
    assert stored.status is JobStatus.COMPLETED
    assert stored.attempts == 2


def test_concurrent_workers_process_every_job_exactly_once(
    container: Container,
    uow_factory: UowFactory,
    storage: LocalFileStorage,
    clock: FakeClock,
) -> None:
    principal = principal_of(uow_factory, sign_up(container, "alice@example.com"))
    jobs = [
        upload_and_queue(container, principal, f"lot-{index}.csv", f"nom\nclient{index}\n".encode())
        for index in range(20)
    ]
    processor = worker(uow_factory, storage, clock)
    errors: list[BaseException] = []

    def drain_queue() -> None:
        try:
            while processor.execute():
                pass
        except BaseException as error:  # remonté au thread principal pour l'assertion
            errors.append(error)

    threads = [threading.Thread(target=drain_queue) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)

    assert errors == []
    for job in jobs:
        stored = container.get_csv_job.execute(principal, job_id=job.id)
        assert stored.status is JobStatus.COMPLETED
        assert stored.attempts == 1
        assert storage.size(output_key_for(job.id)) > 0


def test_the_purge_deletes_expired_rows_and_files(
    container: Container,
    uow_factory: UowFactory,
    storage: LocalFileStorage,
    clock: FakeClock,
    engine: Engine,
) -> None:
    principal = principal_of(uow_factory, sign_up(container, "alice@example.com"))
    first = upload_and_queue(container, principal, "a.csv", b"nom\nAlice\n")
    upload_and_queue(container, principal, "b.csv", b"nom\nBob\n")
    worker(uow_factory, storage, clock).execute()
    clock.advance(timedelta(hours=24))

    assert container.purge_expired_jobs.execute() == 2

    with engine.connect() as connection:
        remaining = connection.execute(text("SELECT count(*) FROM csv_jobs")).scalar_one()
    assert remaining == 0
    with pytest.raises(StoredObjectMissingError):
        storage.size(first.input_key)


def test_an_expired_download_link_stops_working_after_expiry(  # CA-04
    container: Container,
    uow_factory: UowFactory,
    storage: LocalFileStorage,
    clock: FakeClock,
) -> None:
    principal = principal_of(uow_factory, sign_up(container, "alice@example.com"))
    job = upload_and_queue(container, principal, "a.csv", b"nom\nAlice\n")
    worker(uow_factory, storage, clock).execute()
    exported = container.download_csv_job.execute(principal, job_id=job.id)
    assert b"".join(exported.chunks)

    clock.advance(timedelta(hours=24))

    with pytest.raises(DomainError) as info:
        container.download_csv_job.execute(principal, job_id=job.id)
    assert info.value.code == "JOB_NOT_FOUND"


def test_a_removed_member_loses_access_at_once(
    container: Container, uow_factory: UowFactory
) -> None:
    admin_id = sign_up(container, "admin@example.com")
    analyst_id = sign_up(container, "analyst@example.com")
    # L'analyste quitte son propre espace pour rejoindre celui de l'administrateur.
    own_workspace = principal_of(uow_factory, analyst_id).membership
    assert own_workspace is not None
    with uow_factory() as uow:
        uow.workspaces.remove_membership(own_workspace.workspace_id, analyst_id)
        uow.commit()
    container.add_member.execute(
        principal_of(uow_factory, admin_id), email="analyst@example.com", role=Role.ANALYST
    )
    analyst = principal_of(uow_factory, analyst_id)
    job = upload_and_queue(container, analyst, "a.csv", b"nom\nAlice\n")
    assert container.get_csv_job.execute(analyst, job_id=job.id).id == job.id

    container.remove_member.execute(principal_of(uow_factory, admin_id), user_id=analyst_id)

    outsider = principal_of(uow_factory, analyst_id)
    assert container.list_csv_jobs.execute(outsider, status=None, offset=0, limit=20) == ([], 0)
