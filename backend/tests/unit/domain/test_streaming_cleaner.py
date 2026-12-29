"""Traitement en flux : même résultat qu'un traitement global, quelle que soit la taille.

Les doublons qui traversent une frontière de morceau sont le cas le plus risqué : ces tests
les provoquent volontairement (données aléatoires, peu de valeurs, morceaux de 1 à 50 lignes).
"""

from __future__ import annotations

import random

import pytest

from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.pipeline import StreamingCleaner, clean_table
from csvclinic.domain.cleaning.table import Row, Table
from csvclinic.domain.errors import DomainError

HEADERS: Row = ("c1", "c2", "c3")


def random_rows(seed: int, count: int) -> list[Row]:
    rng = random.Random(seed)
    values = ["a", "A1", " a ", "N/A", "null", "", "=x", "-1", "b"]
    return [tuple(rng.choice(values) for _ in HEADERS) for _ in range(count)]


def run_by_chunks(cleaner: StreamingCleaner, rows: list[Row], chunk: int) -> list[Row]:
    exported: list[Row] = []
    for start in range(0, len(rows), chunk):
        exported.extend(cleaner.clean_rows(rows[start : start + chunk]))
    return exported


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("chunk", [1, 2, 7, 50])
def test_streaming_matches_the_single_pass_result(seed: int, chunk: int) -> None:
    rows = random_rows(seed, 200)
    options = CleaningOptions()
    expected = clean_table(Table(headers=HEADERS, rows=tuple(rows)), options)

    cleaner = StreamingCleaner(options)
    headers = cleaner.clean_headers(HEADERS)
    exported = run_by_chunks(cleaner, rows, chunk)

    assert headers == expected.table.headers
    assert tuple(exported) == expected.table.rows
    assert cleaner.report == expected.report


def test_a_duplicate_straddling_two_chunks_is_removed() -> None:
    cleaner = StreamingCleaner(CleaningOptions())

    first = cleaner.clean_rows([("x", "1")])
    second = cleaner.clean_rows([("x", "1"), ("y", "2")])

    assert first == [("x", "1")]
    assert second == [("y", "2")]
    assert cleaner.report.duplicates_removed == 1


def test_duplicates_are_kept_when_deduplication_is_disabled() -> None:
    cleaner = StreamingCleaner(CleaningOptions(remove_exact_duplicates=False))

    cleaner.clean_rows([("x", "1")])
    second = cleaner.clean_rows([("x", "1")])

    assert second == [("x", "1")]
    assert cleaner.report.duplicates_removed == 0


def test_the_row_limit_applies_across_chunks() -> None:
    cleaner = StreamingCleaner(CleaningOptions(), max_rows=5)
    cleaner.clean_rows([(str(index),) for index in range(3)])

    with pytest.raises(DomainError) as info:
        cleaner.clean_rows([(str(index),) for index in range(3, 6)])

    assert info.value.code == "ROW_LIMIT_EXCEEDED"


def test_the_header_is_counted_for_formula_guards_but_not_as_a_row() -> None:
    cleaner = StreamingCleaner(CleaningOptions())

    headers = cleaner.clean_headers(("=entete", "ok"))
    cleaner.clean_rows([("=cmd", "1")])

    assert headers == ("'=entete", "ok")
    assert cleaner.report.rows_in == 1
    assert cleaner.report.formula_escaped_cells == 2
