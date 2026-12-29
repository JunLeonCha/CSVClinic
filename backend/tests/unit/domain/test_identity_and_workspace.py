"""Règles d'identité et d'espace : e-mail, mot de passe, rétention, rôles, dernier admin."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

import pytest

from csvclinic.domain.errors import DomainError
from csvclinic.domain.identity.value_objects import Email, ensure_password_policy
from csvclinic.domain.workspace.entities import Membership, Workspace, ensure_admin_remains
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role
from tests.fakes import T0

WORKSPACE = UUID(int=10)
ADMIN = UUID(int=1)
ANALYST = UUID(int=2)


def test_email_is_normalized() -> None:
    email = Email.parse("  Alice@Example.COM ")

    assert email.value == "alice@example.com"
    assert email.local_part == "alice"


@pytest.mark.parametrize("raw", ["pas-un-mail", "a@b", "a b@c.io", "x" * 250 + "@x.io"])
def test_invalid_emails_are_rejected(raw: str) -> None:
    with pytest.raises(DomainError) as info:
        Email.parse(raw)
    assert info.value.code == "INVALID_EMAIL"
    assert info.value.field == "email"


def test_password_policy_bounds() -> None:
    ensure_password_policy("x" * 12)
    ensure_password_policy("x" * 128)

    for raw in ("court", "x" * 11, "x" * 129):
        with pytest.raises(DomainError) as info:
            ensure_password_policy(raw)
        assert info.value.code == "WEAK_PASSWORD"


@pytest.mark.parametrize("hours", [1, 24])
def test_retention_accepts_the_documented_range(hours: int) -> None:
    assert RetentionPolicy.of(hours).hours == hours


@pytest.mark.parametrize("hours", [0, 25, -1])
def test_retention_rejects_values_outside_the_range(hours: int) -> None:
    with pytest.raises(DomainError) as info:
        RetentionPolicy.of(hours)
    assert info.value.code == "RETENTION_OUT_OF_RANGE"


def test_workspace_changes_retention_through_its_policy() -> None:
    workspace = Workspace(WORKSPACE, "Espace", RetentionPolicy(24), T0)

    workspace.change_retention(2)

    assert workspace.retention.hours == 2


def test_admin_can_manage_any_resource_of_the_workspace() -> None:
    admin = Membership(WORKSPACE, ADMIN, Role.ADMIN)

    assert admin.can_manage(created_by=ANALYST) is True


def test_analyst_can_only_manage_their_own_resources() -> None:
    analyst = Membership(WORKSPACE, ANALYST, Role.ANALYST)

    assert analyst.can_manage(created_by=ANALYST) is True
    assert analyst.can_manage(created_by=ADMIN) is False


def test_only_admins_pass_the_admin_guard() -> None:
    Membership(WORKSPACE, ADMIN, Role.ADMIN).ensure_admin()

    with pytest.raises(DomainError) as info:
        Membership(WORKSPACE, ANALYST, Role.ANALYST).ensure_admin()
    assert info.value.code == "ADMIN_REQUIRED"


def test_the_last_admin_cannot_leave_the_workspace() -> None:
    admin = Membership(WORKSPACE, ADMIN, Role.ADMIN)

    with pytest.raises(DomainError) as info:
        ensure_admin_remains(admin, admin_count=1)
    assert info.value.code == "LAST_ADMIN"

    ensure_admin_remains(admin, admin_count=2)
    ensure_admin_remains(replace(admin, role=Role.ANALYST, user_id=ANALYST), admin_count=1)
