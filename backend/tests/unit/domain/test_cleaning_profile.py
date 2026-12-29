"""Profils de nettoyage : nom valide, versions successives et trace des règles (historique)."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

import pytest

from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import (
    PROFILE_NAME_MAX_LENGTH,
    CleaningProfile,
    ProfileName,
)
from csvclinic.domain.errors import DomainError
from tests.fakes import T0

ACTOR = UUID(int=1)
OTHER = UUID(int=2)


def make_profile(options: CleaningOptions | None = None) -> CleaningProfile:
    return CleaningProfile.create(
        profile_id=UUID(int=10),
        workspace_id=UUID(int=20),
        name=ProfileName.parse("Import CRM"),
        options=options or CleaningOptions(),
        actor=ACTOR,
        now=T0,
    )


def test_a_new_profile_starts_at_version_one_authored_by_its_creator() -> None:
    profile = make_profile()

    assert profile.version == 1
    assert profile.current.changed_by == ACTOR
    assert profile.created_by == ACTOR


@pytest.mark.parametrize("raw", ["", "   ", "x" * (PROFILE_NAME_MAX_LENGTH + 1), "nom\x00"])
def test_invalid_names_are_rejected(raw: str) -> None:
    with pytest.raises(DomainError) as info:
        ProfileName.parse(raw)
    assert info.value.code == "INVALID_PROFILE_NAME"
    assert info.value.field == "name"


def test_names_are_trimmed() -> None:
    assert ProfileName.parse("  Import CRM  ").value == "Import CRM"


def test_changing_the_rules_creates_a_new_version() -> None:
    profile = make_profile()

    new_version = profile.revise(
        name=profile.name,
        options=CleaningOptions(trim_values=False),
        actor=OTHER,
        now=T0 + timedelta(minutes=5),
    )

    assert new_version is not None
    assert new_version.number == 2
    assert new_version.changed_by == OTHER
    assert profile.version == 2
    assert profile.current.options == CleaningOptions(trim_values=False)
    assert profile.updated_at == T0 + timedelta(minutes=5)


def test_renaming_alone_does_not_create_a_version() -> None:
    profile = make_profile()

    result = profile.revise(
        name=ProfileName.parse("Nouveau nom"),
        options=CleaningOptions(),
        actor=OTHER,
        now=T0 + timedelta(minutes=1),
    )

    assert result is None
    assert profile.version == 1
    assert profile.name.value == "Nouveau nom"


def test_saving_without_any_change_is_refused() -> None:
    profile = make_profile()

    with pytest.raises(DomainError) as info:
        profile.revise(name=profile.name, options=CleaningOptions(), actor=OTHER, now=T0)

    assert info.value.code == "NO_CHANGE"


def test_the_rules_source_names_the_profile_and_its_current_version() -> None:
    profile = make_profile()
    profile.revise(
        name=profile.name,
        options=CleaningOptions(remove_exact_duplicates=False),
        actor=ACTOR,
        now=T0,
    )

    source = profile.rules_source()

    assert source.profile_id == profile.id
    assert source.profile_name == "Import CRM"
    assert source.profile_version == 2
