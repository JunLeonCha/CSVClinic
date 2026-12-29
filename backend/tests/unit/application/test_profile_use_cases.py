"""Use cases des profils de nettoyage : création, permissions, historique des règles."""

from __future__ import annotations

import io

import pytest

from csvclinic.domain.cleaning.job import JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.errors import DomainError
from csvclinic.domain.workspace.value_objects import Role
from tests.unit.application.stack import Stack


def admin_and_analyst(stack: Stack):  # type: ignore[no-untyped-def]
    admin_view = stack.sign_up("admin@example.com")
    analyst_view = stack.sign_up("analyst@example.com")
    stack.detach_from_workspace(analyst_view)
    admin = stack.principal_for(admin_view)
    stack.add_member().execute(admin, email="analyst@example.com", role=Role.ANALYST)
    return admin, stack.principal_for(analyst_view)


def test_a_member_creates_a_profile_at_version_one() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    profile = stack.create_profile().execute(
        admin, name="  Import CRM ", options=CleaningOptions(trim_values=False)
    )

    assert profile.name.value == "Import CRM"
    assert profile.version == 1
    assert stack.get_profile().execute(admin, profile_id=profile.id) == profile


def test_profile_names_are_unique_within_a_workspace() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())

    assert info.value.code == "PROFILE_NAME_TAKEN"


def test_the_same_name_is_free_in_another_workspace() -> None:
    stack = Stack()
    alice = stack.principal_for(stack.sign_up("alice@example.com"))
    bob = stack.principal_for(stack.sign_up("bob@example.com"))
    stack.create_profile().execute(alice, name="CRM", options=CleaningOptions())

    profile = stack.create_profile().execute(bob, name="CRM", options=CleaningOptions())

    assert profile.name.value == "CRM"


def test_revising_the_rules_keeps_every_version_in_the_history() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    profile = stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())

    stack.revise_profile().execute(
        admin,
        profile_id=profile.id,
        name="CRM",
        options=CleaningOptions(normalize_empty_values=False),
    )

    entries, total = stack.list_profile_versions().execute(
        admin, profile_id=profile.id, offset=0, limit=20
    )
    assert total == 2
    assert [entry.version.number for entry in entries] == [2, 1]
    assert entries[0].version.options == CleaningOptions(normalize_empty_values=False)
    assert entries[1].version.options == CleaningOptions()
    assert entries[0].changed_by_email == "alice@example.com"  # l'administrateur du banc d'essai


def test_an_analyst_revises_their_own_profile_but_not_the_admins() -> None:
    stack = Stack()
    admin, analyst = admin_and_analyst(stack)
    admin_profile = stack.create_profile().execute(admin, name="Admin", options=CleaningOptions())
    own_profile = stack.create_profile().execute(analyst, name="Mien", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.revise_profile().execute(
            analyst,
            profile_id=admin_profile.id,
            name="Admin",
            options=CleaningOptions(trim_values=False),
        )
    assert info.value.code == "ACTION_NOT_ALLOWED"

    updated = stack.revise_profile().execute(
        analyst,
        profile_id=own_profile.id,
        name="Mien",
        options=CleaningOptions(trim_values=False),
    )
    assert updated.version == 2


def test_saving_without_change_is_refused() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    profile = stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.revise_profile().execute(
            admin, profile_id=profile.id, name="CRM", options=CleaningOptions()
        )
    assert info.value.code == "NO_CHANGE"


def test_renaming_onto_an_existing_name_is_refused() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())
    other = stack.create_profile().execute(admin, name="Autre", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.revise_profile().execute(
            admin, profile_id=other.id, name="CRM", options=CleaningOptions()
        )
    assert info.value.code == "PROFILE_NAME_TAKEN"


def test_profiles_of_another_workspace_are_not_found() -> None:
    stack = Stack()
    alice = stack.principal_for(stack.sign_up("alice@example.com"))
    bob = stack.principal_for(stack.sign_up("bob@example.com"))
    profile = stack.create_profile().execute(alice, name="CRM", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.get_profile().execute(bob, profile_id=profile.id)

    assert info.value.code == "PROFILE_NOT_FOUND"
    assert stack.list_profiles().execute(bob, offset=0, limit=20) == ([], 0)


def test_a_user_outside_any_workspace_cannot_create_a_profile() -> None:
    stack = Stack()
    view = stack.sign_up()
    stack.detach_from_workspace(view)

    with pytest.raises(DomainError) as info:
        stack.create_profile().execute(
            stack.principal_for(view), name="CRM", options=CleaningOptions()
        )

    assert info.value.code == "NO_WORKSPACE"


def test_deleting_a_profile_keeps_the_rules_trace_of_the_jobs_that_used_it() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    profile = stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())
    job = stack.upload_csv().execute(
        admin, original_filename="clients.csv", source=io.BytesIO(b"nom\nAlice\n")
    )
    stack.run_csv_job().execute(
        admin, job_id=job.id, options=CleaningOptions(), profile_id=profile.id
    )

    stack.delete_profile().execute(admin, profile_id=profile.id)

    stored = stack.db.jobs[job.id]
    assert stored.status is JobStatus.QUEUED
    assert stored.rules_source is not None
    assert stored.rules_source.profile_id is None
    assert stored.rules_source.profile_name == "CRM"
    assert stored.rules_source.profile_version == 1
    with pytest.raises(DomainError):
        stack.get_profile().execute(admin, profile_id=profile.id)


def test_an_analyst_cannot_delete_the_admins_profile() -> None:
    stack = Stack()
    admin, analyst = admin_and_analyst(stack)
    profile = stack.create_profile().execute(admin, name="Admin", options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.delete_profile().execute(analyst, profile_id=profile.id)

    assert info.value.code == "ACTION_NOT_ALLOWED"
