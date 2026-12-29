"""Use cases de l'espace : rétention, membres, dernier administrateur, hors espace."""

from __future__ import annotations

import pytest

from csvclinic.application.identity_use_cases import SessionView
from csvclinic.domain.errors import DomainError
from csvclinic.domain.workspace.value_objects import Role
from tests.unit.application.stack import Stack


def admin_and_analyst(stack: Stack) -> tuple[SessionView, SessionView]:
    admin_view = stack.sign_up("admin@example.com")
    analyst_view = stack.sign_up("analyst@example.com")
    stack.detach_from_workspace(analyst_view)
    stack.add_member().execute(
        stack.principal_for(admin_view), email="analyst@example.com", role=Role.ANALYST
    )
    return admin_view, analyst_view


def test_admin_changes_the_retention_within_the_documented_range() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    workspace = stack.update_retention().execute(admin, hours=2)

    assert workspace.retention.hours == 2
    assert stack.db.workspaces[workspace.id].retention.hours == 2


def test_retention_outside_the_range_is_a_validation_error() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        stack.update_retention().execute(admin, hours=25)

    assert info.value.code == "RETENTION_OUT_OF_RANGE"
    assert info.value.field == "retentionHours"


def test_an_analyst_cannot_change_the_retention() -> None:
    stack = Stack()
    _, analyst_view = admin_and_analyst(stack)

    with pytest.raises(DomainError) as info:
        stack.update_retention().execute(stack.principal_for(analyst_view), hours=2)

    assert info.value.code == "ADMIN_REQUIRED"


def test_adding_a_member_requires_an_existing_account() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        stack.add_member().execute(admin, email="inconnu@example.com", role=Role.ANALYST)

    assert info.value.code == "USER_NOT_FOUND"


def test_a_member_cannot_be_added_twice() -> None:
    stack = Stack()
    admin_view = stack.sign_up()

    with pytest.raises(DomainError) as info:
        stack.add_member().execute(
            stack.principal_for(admin_view), email="alice@example.com", role=Role.ANALYST
        )

    assert info.value.code == "ALREADY_MEMBER"


def test_an_account_already_in_another_workspace_cannot_be_added() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up("admin@example.com"))
    stack.sign_up("bob@example.com")

    with pytest.raises(DomainError) as info:
        stack.add_member().execute(admin, email="bob@example.com", role=Role.ANALYST)

    assert info.value.code == "USER_IN_ANOTHER_WORKSPACE"


def test_members_are_listed_page_by_page() -> None:
    stack = Stack()
    admin_view, _ = admin_and_analyst(stack)
    third_view = stack.sign_up("third@example.com")
    stack.detach_from_workspace(third_view)
    admin = stack.principal_for(admin_view)
    stack.add_member().execute(admin, email="third@example.com", role=Role.ANALYST)

    first_page, total = stack.list_members().execute(admin, offset=0, limit=2)
    second_page, _ = stack.list_members().execute(admin, offset=2, limit=2)

    assert total == 3
    assert len(first_page) == 2
    assert len(second_page) == 1
    assert {member.email.value for member in first_page + second_page} == {
        "admin@example.com",
        "analyst@example.com",
        "third@example.com",
    }


def test_the_last_admin_cannot_remove_themselves() -> None:
    stack = Stack()
    admin_view = stack.sign_up()

    with pytest.raises(DomainError) as info:
        stack.remove_member().execute(stack.principal_for(admin_view), user_id=admin_view.user.id)

    assert info.value.code == "LAST_ADMIN"


def test_an_admin_removes_an_analyst_who_then_sees_no_workspace() -> None:
    stack = Stack()
    admin_view, analyst_view = admin_and_analyst(stack)

    stack.remove_member().execute(stack.principal_for(admin_view), user_id=analyst_view.user.id)

    assert stack.db.memberships.get(analyst_view.user.id) is None
    with pytest.raises(DomainError) as info:
        stack.remove_member().execute(stack.principal_for(admin_view), user_id=analyst_view.user.id)
    assert info.value.code == "MEMBERSHIP_NOT_FOUND"


def test_an_analyst_cannot_manage_members() -> None:
    stack = Stack()
    _, analyst_view = admin_and_analyst(stack)

    with pytest.raises(DomainError) as info:
        stack.list_members().execute(stack.principal_for(analyst_view), offset=0, limit=20)

    assert info.value.code == "ADMIN_REQUIRED"


def test_workspace_reads_are_not_found_outside_a_workspace() -> None:
    stack = Stack()
    view = stack.sign_up()
    stack.detach_from_workspace(view)

    with pytest.raises(DomainError) as info:
        stack.get_workspace().execute(stack.principal_for(view))

    assert info.value.code == "NOT_FOUND"
