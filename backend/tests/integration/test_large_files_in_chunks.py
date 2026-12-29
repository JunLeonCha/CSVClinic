"""Gros fichiers traités par morceaux sur PostgreSQL : doublons entre morceaux et limites."""

from __future__ import annotations

import io
from datetime import timedelta
from functools import partial
from pathlib import Path
from uuid import UUID

import pytest

from csvclinic.application.access import Principal
from csvclinic.application.policies import ProcessingPolicy
from csvclinic.application.processing_use_cases import ProcessNextCsvJob
from csvclinic.bootstrap import Adapters, Container, build_container
from csvclinic.domain.cleaning.job import JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.errors import DomainError
from csvclinic.infrastructure.csv_codec import PandasTableCodec
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from csvclinic.infrastructure.seen_rows import SqliteSeenRowsStore
from csvclinic.infrastructure.settings import Settings
from csvclinic.infrastructure.storage import LocalFileStorage
from tests.fakes import FakeClock

PASSWORD = "mot-de-passe-long-1"
MAX_ROWS = 200_000
CHUNK_ROWS = 1_000


def big_csv(rows: int, distinct: int) -> bytes:
    lines = ["ref,valeur"] + [f"{index % distinct},v{index % distinct}" for index in range(rows)]
    return ("\n".join(lines) + "\n").encode()


def principal_for(uow_factory: partial[SqlAlchemyUnitOfWork], user_id: UUID) -> Principal:
    with uow_factory() as uow:
        return Principal(user_id=user_id, membership=uow.workspaces.get_membership(user_id))


@pytest.fixture
def container_for_chunks(
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
) -> Container:
    settings = Settings(
        _env_file=None,
        session_secret="secret-de-test-123456",
        max_data_rows=MAX_ROWS,
        processing_chunk_rows=CHUNK_ROWS,
    )
    return build_container(
        settings,
        Adapters(clock=clock, storage=storage, uow_factory=uow_factory),
    )


def test_a_large_file_is_cleaned_in_chunks_with_exact_deduplication(
    container_for_chunks: Container,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
) -> None:
    container = container_for_chunks
    user_id = container.register_user.execute(
        email="alice@example.com", password=PASSWORD
    ).view.user.id
    principal = principal_for(uow_factory, user_id)
    # 60 000 lignes, dont 15 000 doublons, chacun dans un autre morceau que son original.
    job = container.upload_csv.execute(
        principal,
        original_filename="gros.csv",
        source=io.BytesIO(big_csv(rows=60_000, distinct=45_000)),
    )
    assert job.profile.row_count == 60_000
    container.run_csv_job.execute(principal, job_id=job.id, options=CleaningOptions())

    worker = ProcessNextCsvJob(
        uow_factory=uow_factory,
        storage=storage,
        codec=PandasTableCodec(),
        seen_rows=SqliteSeenRowsStore(),
        clock=clock,
        policy=ProcessingPolicy(
            lease=timedelta(minutes=5),
            max_attempts=3,
            max_rows=MAX_ROWS,
            chunk_rows=CHUNK_ROWS,
        ),
    )
    assert worker.execute() is True

    stored = container.get_csv_job.execute(principal, job_id=job.id)
    assert stored.status is JobStatus.COMPLETED
    assert stored.report is not None
    assert stored.report.rows_in == 60_000
    assert stored.report.rows_out == 45_000
    assert stored.report.duplicates_removed == 15_000
    assert stored.processed_rows == 60_000
    exported = container.download_csv_job.execute(principal, job_id=job.id)
    content = b"".join(exported.chunks)
    assert exported.size == len(content)
    assert content.count(b"\n") == 1 + 45_000


def test_a_file_above_the_configured_row_limit_is_refused_at_import(
    container_for_chunks: Container,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    tmp_path: Path,
) -> None:
    container = container_for_chunks
    user_id = container.register_user.execute(
        email="bob@example.com", password=PASSWORD
    ).view.user.id
    principal = principal_for(uow_factory, user_id)

    with pytest.raises(DomainError) as info:
        container.upload_csv.execute(
            principal,
            original_filename="trop-gros.csv",
            source=io.BytesIO(big_csv(rows=MAX_ROWS + 1, distinct=10)),
        )

    assert info.value.code == "ROW_LIMIT_EXCEEDED"
    uploads = tmp_path / "uploads"
    assert not uploads.exists() or not any(uploads.iterdir())  # aucun fichier orphelin
