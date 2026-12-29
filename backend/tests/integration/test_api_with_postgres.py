"""Parcours HTTP complet sur PostgreSQL réel : inscription, import, traitement, export, purge."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from csvclinic.bootstrap import Adapters
from csvclinic.infrastructure.persistence.database import database_is_ready
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from csvclinic.infrastructure.settings import Settings
from csvclinic.infrastructure.storage import LocalFileStorage
from csvclinic.interfaces.http.app import create_app
from tests.fakes import FakeClock

API = "/api/v1"
PASSWORD = "mot-de-passe-long-1"


def build_client(
    engine: Engine,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
) -> TestClient:
    settings = Settings(_env_file=None, session_secret="secret-de-test-123456")
    adapters = Adapters(
        clock=clock,
        storage=storage,
        uow_factory=uow_factory,
        readiness_check=partial(database_is_ready, engine),
    )
    return TestClient(create_app(settings, adapters))


def test_readiness_reflects_the_real_database(
    engine: Engine,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
) -> None:
    client = build_client(engine, uow_factory, storage, clock)

    response = client.get(f"{API}/health/ready")

    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok"}


def test_the_full_journey_over_http_on_postgres(
    engine: Engine,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
    load_fixture: Callable[[str], bytes],
) -> None:
    client = build_client(engine, uow_factory, storage, clock)
    registered = client.post(
        f"{API}/auth/register", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert registered.status_code == 201, registered.text
    headers = {"X-CSRF-Token": registered.json()["csrfToken"]}

    created = client.post(
        f"{API}/csv/jobs",
        files={"file": ("clients.csv", load_fixture("bom_utf8.csv"), "text/csv")},
        headers=headers,
    )
    assert created.status_code == 201
    job_url = f"{API}/csv/jobs/{created.json()['id']}"
    assert client.post(f"{job_url}/run", json={}, headers=headers).status_code == 202

    client.app.state.container.process_next_job.execute()  # type: ignore[attr-defined]

    finished = client.get(job_url).json()
    assert finished["status"] == "COMPLETED"
    assert finished["report"]["duplicatesRemoved"] == 1
    download = client.get(f"{job_url}/download")
    assert download.content.startswith(b"\xef\xbb\xbfnom,ville,montant,statut\n")

    assert client.delete(job_url, headers=headers).status_code == 204
    assert client.get(job_url).status_code == 404
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM csv_jobs")).scalar_one() == 0
