"""Use cases d'identité : inscription, connexion, sessions et espace attribué à l'inscription."""

from __future__ import annotations

from datetime import timedelta

import pytest

from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.workspace.value_objects import Role
from tests.unit.application.stack import PASSWORD, Stack


def test_register_creates_the_account_its_workspace_and_an_admin_session() -> None:
    stack = Stack()

    issued = stack.register_user().execute(email="Alice@Example.com", password=PASSWORD)

    view = issued.view
    assert view.user.email.value == "alice@example.com"
    assert view.membership is not None
    assert view.membership.role is Role.ADMIN
    assert view.workspace is not None
    assert view.workspace.name == "Espace de alice"
    assert view.workspace.retention.hours == 24
    assert issued.token == "token-1"
    assert f"fp:{issued.token}" in stack.db.sessions


def test_registering_twice_with_the_same_email_is_a_conflict() -> None:
    stack = Stack()
    stack.sign_up("alice@example.com")

    with pytest.raises(DomainError) as info:
        stack.sign_up("ALICE@example.com")

    assert info.value.code == "EMAIL_ALREADY_REGISTERED"
    assert info.value.field == "email"


def test_a_weak_password_is_rejected_before_anything_is_stored() -> None:
    stack = Stack()

    with pytest.raises(DomainError) as info:
        stack.register_user().execute(email="alice@example.com", password="court")

    assert info.value.code == "WEAK_PASSWORD"
    assert stack.db.users == {}
    assert stack.db.workspaces == {}


def test_login_opens_a_session_with_the_workspace_of_the_user() -> None:
    stack = Stack()
    stack.sign_up("alice@example.com")

    issued = stack.authenticate_user().execute(email="alice@example.com", password=PASSWORD)

    assert issued.view.workspace is not None
    assert issued.view.membership is not None
    assert issued.view.membership.role is Role.ADMIN


def test_wrong_password_and_unknown_email_give_the_same_generic_error() -> None:
    stack = Stack()
    stack.sign_up("alice@example.com")

    with pytest.raises(DomainError) as wrong_password:
        stack.authenticate_user().execute(email="alice@example.com", password="faux-mot-de-passe")
    with pytest.raises(DomainError) as unknown_user:
        stack.authenticate_user().execute(email="bob@example.com", password="faux-mot-de-passe")

    assert wrong_password.value.code == unknown_user.value.code == "INVALID_CREDENTIALS"
    assert wrong_password.value.message == unknown_user.value.message


def test_login_attempts_are_rate_limited_per_email() -> None:
    stack = Stack(login_rate_limit=3)
    stack.sign_up("alice@example.com")
    for _ in range(3):
        with pytest.raises(DomainError):
            stack.authenticate_user().execute(email="alice@example.com", password="mauvais-mot")

    with pytest.raises(DomainError) as info:
        stack.authenticate_user().execute(email="alice@example.com", password=PASSWORD)

    assert info.value.kind is ErrorKind.RATE_LIMITED
    assert info.value.details["retryAfterSeconds"] > 0


def test_an_active_session_exposes_the_csrf_token_and_membership() -> None:
    stack = Stack()
    issued = stack.register_user().execute(email="alice@example.com", password=PASSWORD)

    view = stack.get_current_session().execute(issued.token)

    assert view.csrf_token == stack.db.sessions[f"fp:{issued.token}"].csrf_token
    assert view.membership is not None


def test_an_expired_session_is_refused_and_removed() -> None:
    stack = Stack()
    issued = stack.register_user().execute(email="alice@example.com", password=PASSWORD)

    stack.clock.advance(timedelta(hours=13))

    with pytest.raises(DomainError) as info:
        stack.get_current_session().execute(issued.token)
    assert info.value.code == "SESSION_INVALID"
    assert stack.db.sessions == {}


def test_ending_a_session_removes_it() -> None:
    stack = Stack()
    issued = stack.register_user().execute(email="alice@example.com", password=PASSWORD)

    stack.end_session().execute(issued.token)

    with pytest.raises(DomainError):
        stack.get_current_session().execute(issued.token)


def test_a_user_outside_any_workspace_keeps_an_account_without_membership() -> None:
    stack = Stack()
    view = stack.sign_up("alice@example.com")
    stack.detach_from_workspace(view)
    issued = stack.authenticate_user().execute(email="alice@example.com", password=PASSWORD)

    assert issued.view.membership is None
    assert issued.view.workspace is None
