"""Profils, versions et traces de règles sur PostgreSQL : contraintes et survie de l'historique."""

from __future__ import annotations

from datetime import timedelta
from functools import partial
from uuid import uuid4

import pytest

from csvclinic.application.ports import UnitOfWork
from csvclinic.domain.cleaning.csv_format import InputProfile
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import CleaningProfile, ProfileName
from csvclinic.domain.errors import DomainError
from csvclinic.domain.identity.entities import User
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import Membership, Workspace
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from tests.fakes import T0

PROFILE = InputProfile(delimiter=",", has_header=True, column_count=2, row_count=2)


def seed_account(uow: UnitOfWork) -> tuple[User, Workspace]:
    user = User(uuid4(), Email("admin@example.com"), "hash", T0)
    workspace = Workspace(uuid4(), "Espace", RetentionPolicy(24), T0)
    uow.users.add(user)
    uow.workspaces.add(workspace)
    uow.workspaces.add_membership(Membership(workspace.id, user.id, Role.ADMIN), joined_at=T0)
    return user, workspace


def new_profile(user: User, workspace: Workspace, name: str) -> CleaningProfile:
    return CleaningProfile.create(
        profile_id=uuid4(),
        workspace_id=workspace.id,
        name=ProfileName.parse(name),
        options=CleaningOptions(),
        actor=user.id,
        now=T0,
    )


def test_versions_survive_a_round_trip_and_are_listed_newest_first(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        profile = new_profile(user, workspace, "CRM")
        uow.profiles.add(profile)
        uow.commit()

    with uow_factory() as uow:
        stored = uow.profiles.get_for_update(profile.id, workspace.id)
        assert stored is not None
        version = stored.revise(
            name=stored.name,
            options=CleaningOptions(trim_values=False),
            actor=user.id,
            now=T0 + timedelta(minutes=1),
        )
        assert version is not None
        uow.profiles.save(stored, new_version=True)
        uow.commit()

    with uow_factory() as uow:
        reloaded = uow.profiles.get(profile.id, workspace.id)
        entries, total = uow.profiles.list_versions(profile.id, offset=0, limit=10)
        first = uow.profiles.get_version(profile.id, 1)

    assert reloaded is not None
    assert reloaded.version == 2
    assert reloaded.current.options == CleaningOptions(trim_values=False)
    assert total == 2
    assert [entry.version.number for entry in entries] == [2, 1]
    assert entries[0].changed_by_email == "admin@example.com"
    assert first is not None
    assert first.options == CleaningOptions()


def test_two_profiles_cannot_share_a_name_in_one_workspace(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        uow.profiles.add(new_profile(user, workspace, "CRM"))
        uow.commit()

    def second_profile_with_the_same_name() -> None:
        with uow_factory() as uow:
            admin = uow.users.get_by_email(Email("admin@example.com"))
            assert admin is not None
            membership = uow.workspaces.get_membership(admin.id)
            assert membership is not None
            workspace = uow.workspaces.get(membership.workspace_id)
            assert workspace is not None
            uow.profiles.add(new_profile(admin, workspace, "CRM"))
            uow.commit()

    with pytest.raises(DomainError) as info:
        second_profile_with_the_same_name()
    assert info.value.code == "CONFLICT"


def test_a_job_keeps_the_name_and_version_of_a_profile_that_was_deleted(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        profile = new_profile(user, workspace, "CRM")
        uow.profiles.add(profile)
        job = CsvJob.upload(
            job_id=uuid4(),
            workspace_id=workspace.id,
            created_by=user.id,
            original_filename="clients.csv",
            input_key=f"{uuid4()}/input.csv",
            input_size_bytes=12,
            input_sha256="a" * 64,
            profile=PROFILE,
            now=T0,
            retention=RetentionPolicy(24),
        )
        job.queue(CleaningOptions(), T0, profile.rules_source())
        uow.jobs.add(job)
        uow.commit()

    with uow_factory() as uow:
        uow.profiles.delete(profile.id)
        uow.commit()

    with uow_factory() as uow:
        stored = uow.jobs.find_visible(job.id, workspace.id, T0)

    assert stored is not None
    assert stored.status is JobStatus.QUEUED
    assert stored.rules_source is not None
    assert stored.rules_source.profile_id is None
    assert stored.rules_source.profile_name == "CRM"
    assert stored.rules_source.profile_version == 1


def test_processed_rows_are_persisted_as_the_worker_progresses(
    uow_factory: partial[SqlAlchemyUnitOfWork],
) -> None:
    with uow_factory() as uow:
        user, workspace = seed_account(uow)
        job = CsvJob.upload(
            job_id=uuid4(),
            workspace_id=workspace.id,
            created_by=user.id,
            original_filename="clients.csv",
            input_key=f"{uuid4()}/input.csv",
            input_size_bytes=12,
            input_sha256="b" * 64,
            profile=PROFILE,
            now=T0,
            retention=RetentionPolicy(24),
        )
        job.queue(CleaningOptions(), T0)
        job.claim(T0, lease=timedelta(minutes=1), max_attempts=3)
        uow.jobs.add(job)
        uow.commit()

    with uow_factory() as uow:
        processing = uow.jobs.get_for_update(job.id)
        assert processing is not None
        processing.record_progress(20_000, T0 + timedelta(seconds=5))
        uow.jobs.save(processing)
        uow.commit()

    with uow_factory() as uow:
        stored = uow.jobs.find_visible(job.id, workspace.id, T0)

    assert stored is not None
    assert stored.processed_rows == 20_000
