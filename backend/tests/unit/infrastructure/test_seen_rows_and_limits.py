"""Index des doublons hors mémoire, et bornes des limites configurables (V2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from csvclinic.domain.cleaning.pipeline import InMemorySeenRows, fingerprint
from csvclinic.infrastructure.seen_rows import SqliteSeenRowsStore
from csvclinic.infrastructure.settings import Settings


def test_the_sqlite_index_recognises_a_row_seen_before() -> None:
    with SqliteSeenRowsStore().open() as seen:
        first = fingerprint(("A", "1"))

        assert seen.add(first) is True
        assert seen.add(first) is False
        assert seen.add(fingerprint(("A", "2"))) is True


def test_the_sqlite_index_agrees_with_the_in_memory_one_over_many_rows() -> None:
    rows = [(str(index % 700), "x") for index in range(5_000)]
    memory = InMemorySeenRows()
    expected = [memory.add(fingerprint(row)) for row in rows]

    with SqliteSeenRowsStore().open() as seen:
        actual = [seen.add(fingerprint(row)) for row in rows]

    assert actual == expected


def test_the_fingerprint_separates_cells_that_could_be_confused() -> None:
    assert fingerprint(("ab", "c")) != fingerprint(("a", "bc"))
    assert fingerprint(("", "x")) != fingerprint(("x", ""))


def test_default_limits_are_the_documented_mvp_values() -> None:
    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 10
    assert settings.max_data_rows == 100_000
    assert settings.processing_chunk_rows == 20_000


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_upload_mb", 2048),
        ("max_data_rows", 20_000_000),
        ("processing_chunk_rows", 500),
    ],
)
def test_limits_outside_their_safe_range_are_refused(field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


def test_large_files_can_be_enabled_by_configuration() -> None:
    settings = Settings(_env_file=None, max_upload_mb=200, max_data_rows=2_000_000)

    assert settings.max_upload_bytes == 200 * 1024 * 1024
    assert settings.max_data_rows == 2_000_000
