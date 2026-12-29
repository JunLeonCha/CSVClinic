"""Fixtures d'intégration : PostgreSQL réel via TEST_DATABASE_URL, schéma créé par Alembic.

Sans TEST_DATABASE_URL, toute la suite d'intégration est ignorée (skip), jamais en échec.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from functools import partial
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from csvclinic.bootstrap import Adapters, Container, build_container
from csvclinic.infrastructure.persistence.database import (
    create_database_engine,
    create_session_factory,
    database_is_ready,
)
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from csvclinic.infrastructure.settings import Settings
from csvclinic.infrastructure.storage import LocalFileStorage
from tests.fakes import FakeClock

BACKEND_ROOT = Path(__file__).resolve().parents[2]
TABLES = (
    "cleaning_profile_versions, cleaning_profiles, sessions, workspace_members, csv_jobs, "
    "workspaces, users"
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.environ.get("TEST_DATABASE_URL"):
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL absent : PostgreSQL requis")
    for item in items:
        if "tests/integration/" in item.nodeid.replace("\\", "/"):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL absent")
    return url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_database_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def clean_database(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))


@pytest.fixture
def uow_factory(engine: Engine, clean_database: None) -> partial[SqlAlchemyUnitOfWork]:
    return partial(SqlAlchemyUnitOfWork, create_session_factory(engine))


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path / "uploads")


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def container(
    engine: Engine,
    uow_factory: partial[SqlAlchemyUnitOfWork],
    storage: LocalFileStorage,
    clock: FakeClock,
) -> Container:
    settings = Settings(
        _env_file=None,
        session_secret="secret-de-test-123456",
        job_lease_seconds=60,
        max_attempts=3,
    )
    adapters = Adapters(
        clock=clock,
        storage=storage,
        uow_factory=uow_factory,
        readiness_check=partial(database_is_ready, engine),
    )
    return build_container(settings, adapters)
