"""Schéma et repositories sur PostgreSQL : migrations, mapping, verrous et contraintes."""

from __future__ import annotations

from datetime import timedelta
from functools import partial
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine

from csvclinic.application.ports import UnitOfWork
from csvclinic.domain.cleaning.csv_format import InputProfile
from csvclinic.domain.cleaning.job import CsvJob, JobFailure, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.errors import DomainError
from csvclinic.domain.identity.entities import AuthSession, User
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import Membership, Workspace
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role
from csvclinic.infrastructure.persistence.models import Base
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from tests.fakes import T0

PROFILE = InputProfile(delimiter=",", has_header=True, column_count=2, row_count=2)


def seed_account(uow: UnitOfWork, email: str = "alice@example.com") -> tuple[User, Workspace]:
    user = User(uuid4(), Email(email), "hash-de-test", T0)
    workspace = Workspace(uuid4(), f"Espace de {email}", RetentionPolicy(24), T0)
    uow.users.add(user)
    uow.workspaces.add(workspace)
    uow.workspaces.add_membership(Membership(workspace.id, user.id, Role.ADMIN), joined_at=T0)
    return user, workspace


def new_job(user: User, workspace: Workspace, name: str = "clients.csv") -> CsvJob:
    return CsvJob.upload(
        job_id=uuid4(),
        workspace_id=workspace.id,
        created_by=user.id,
        original_filename=name,
        input_key=f"{uuid4()}/input.csv",
        input_size_bytes=12,
        input_sha256="a" * 64,
        profile=PROFILE,
        now=T0,
        retention=RetentionPolicy(24),
    )


def test_migrations_produce_exactly_the_schema_described_by_the_orm(engine: Engine) -> None:
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []


def test_accounts_memberships_and_sessions_round_trip(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        uow.sessions.add(AuthSession("empreinte", user.id, "csrf-de-test", T0 + timedelta(hours=1)))
        uow.commit()

    with uow_factory() as uow:
        found = uow.users.get_by_email(Email("alice@example.com"))
        membership = uow.workspaces.get_membership(user.id)
        session = uow.sessions.get("empreinte")

        assert found is not None
        assert found.password_hash == "hash-de-test"
        assert membership == Membership(workspace.id, user.id, Role.ADMIN)
        assert uow.workspaces.count_admins(workspace.id) == 1
        assert session is not None
        assert session.csrf_token == "csrf-de-test"


def test_a_second_account_with_the_same_email_is_a_conflict(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        seed_account(uow)
        uow.commit()

    def second_account() -> None:
        with uow_factory() as uow:
            seed_account(uow)
            uow.commit()

    with pytest.raises(DomainError) as info:
        second_account()
    assert info.value.code == "CONFLICT"


def test_a_user_belongs_to_at_most_one_workspace(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, _ = seed_account(uow)
        other = Workspace(uuid4(), "Autre espace", RetentionPolicy(24), T0)
        uow.workspaces.add(other)
        uow.workspaces.add_membership(Membership(other.id, user.id, Role.ANALYST), joined_at=T0)
        with pytest.raises(DomainError):
            uow.commit()


def test_a_job_keeps_its_options_report_and_failure(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        job = new_job(user, workspace)
        broken = new_job(user, workspace, "casse.csv")
        uow.jobs.add(job)
        uow.jobs.add(broken)
        uow.commit()

    report = CleaningReport(3, 2, 1, 4, 0)
    with uow_factory() as uow:
        stored = uow.jobs.find_visible(job.id, workspace.id, T0)
        assert stored is not None
        assert stored.status is JobStatus.UPLOADED
        assert stored.profile == PROFILE
        stored.queue(CleaningOptions(trim_values=False, has_header=False), T0)
        uow.jobs.save(stored)
        uow.commit()

    with uow_factory() as uow:
        queued = uow.jobs.get_for_update(job.id)
        assert queued is not None
        assert queued.options == CleaningOptions(trim_values=False, has_header=False)
        queued.claim(T0, lease=timedelta(minutes=1), max_attempts=3)
        queued.complete("out/output.csv", report, T0)
        uow.jobs.save(queued)
        uow.commit()

    with uow_factory() as uow:
        completed = uow.jobs.find_visible(job.id, workspace.id, T0)
        assert completed is not None
        assert completed.report == report
        assert completed.output_key == "out/output.csv"
        assert completed.attempts == 1

    with uow_factory() as uow:
        failing = uow.jobs.get_for_update(broken.id)
        assert failing is not None
        failing.queue(CleaningOptions(), T0)
        failing.claim(T0, lease=timedelta(minutes=1), max_attempts=3)
        failing.fail(JobFailure("MALFORMED_CSV", "Ligne 2 : erreur"), T0)
        uow.jobs.save(failing)
        uow.commit()

    with uow_factory() as uow:
        failed = uow.jobs.find_visible(broken.id, workspace.id, T0)
        assert failed is not None
        assert failed.status is JobStatus.FAILED
        assert failed.failure == JobFailure("MALFORMED_CSV", "Ligne 2 : erreur")


def test_jobs_are_only_visible_inside_their_workspace_and_before_expiry(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        job = new_job(user, workspace)
        uow.jobs.add(job)
        uow.commit()

    with uow_factory() as uow:
        assert uow.jobs.find_visible(job.id, uuid4(), T0) is None
        assert uow.jobs.find_visible(job.id, workspace.id, T0) is not None
        assert uow.jobs.find_visible(job.id, workspace.id, job.expires_at) is None


def test_two_workers_never_claim_the_same_queued_job(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        first = new_job(user, workspace, "a.csv")
        second = new_job(user, workspace, "b.csv")
        for job in (first, second):
            job.queue(CleaningOptions(), T0)
            uow.jobs.add(job)
        uow.commit()

    with uow_factory() as worker_one, uow_factory() as worker_two:
        claimed_by_one = worker_one.jobs.claim_next(T0, lease=timedelta(minutes=1))
        assert claimed_by_one is not None
        # Le verrou SKIP LOCKED de la première transaction est tenu : la seconde passe au suivant.
        claimed_by_two = worker_two.jobs.claim_next(T0, lease=timedelta(minutes=1))
        assert claimed_by_two is not None
        assert claimed_by_two.id != claimed_by_one.id


def test_members_are_listed_with_their_total(uow_factory: partial[SqlAlchemyUnitOfWork]) -> None:
    with uow_factory() as uow:
        _, workspace = seed_account(uow, "admin@example.com")
        for index in range(3):
            user = User(uuid4(), Email(f"membre{index}@example.com"), "hash", T0)
            uow.users.add(user)
            uow.workspaces.add_membership(
                Membership(workspace.id, user.id, Role.ANALYST),
                joined_at=T0 + timedelta(seconds=index),
            )
        uow.commit()

    with uow_factory() as uow:
        page, total = uow.workspaces.list_members(workspace.id, offset=0, limit=2)

    assert total == 4
    assert len(page) == 2
    assert page[0].email == Email("admin@example.com")
