"""Pipeline de nettoyage : ordre des transformations, rapport (CV-05) et cas limites (CA-01)."""

from __future__ import annotations

import pytest

from csvclinic.domain.cleaning.csv_format import DEFAULT_MAX_DATA_ROWS as MAX_DATA_ROWS
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.pipeline import clean_table
from csvclinic.domain.cleaning.table import Table
from csvclinic.domain.errors import DomainError, ErrorKind


def make_table(*rows: tuple[str, ...], headers: tuple[str, ...] | None = ("nom", "ville")) -> Table:
    return Table(headers=headers, rows=tuple(rows))


def test_identical_rows_collapse_into_one_and_the_report_says_so() -> None:  # CA-01
    table = make_table(
        ("A1", "Premier"),
        ("A1", "Premier"),
        ("B2", "Second"),
        headers=("ref", "label"),
    )

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("A1", "Premier"), ("B2", "Second"))
    assert result.table.headers == ("ref", "label")
    assert result.report.rows_in == 3
    assert result.report.rows_out == 2
    assert result.report.duplicates_removed == 1


def test_trim_runs_before_duplicate_detection() -> None:
    table = make_table((" Alice ", "Paris"), ("Alice", "Paris"))

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("Alice", "Paris"),)
    assert result.report.duplicates_removed == 1
    assert result.report.cells_modified == 1


def test_empty_markers_are_harmonized_after_trim() -> None:
    table = make_table(("  N/A  ", "x"))

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("", "x"),)
    assert result.report.cells_modified == 1


def test_empty_marker_harmonization_makes_rows_duplicates() -> None:
    table = make_table(("N/A", "x"), ("null", "x"))

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("", "x"),)
    assert result.report.duplicates_removed == 1


def test_cells_modified_only_counts_rows_that_are_kept() -> None:
    table = make_table(("Alice", "x"), (" Alice ", "x"))

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("Alice", "x"),)
    assert result.report.cells_modified == 0


def test_headers_are_trimmed_but_never_harmonized() -> None:
    table = make_table(("a", "b"), headers=("  nom ", "null"))

    result = clean_table(table, CleaningOptions())

    assert result.table.headers == ("nom", "null")


def test_formula_guard_is_applied_to_headers_and_rows_and_counted() -> None:
    table = make_table(("=cmd", "+1"), ("-5", "@x"), headers=("=entete", "ok"))

    result = clean_table(table, CleaningOptions())

    assert result.table.headers == ("'=entete", "ok")
    assert result.table.rows == (("'=cmd", "'+1"), ("'-5", "'@x"))
    assert result.report.formula_escaped_cells == 5


def test_formula_guard_does_not_change_deduplication() -> None:
    table = make_table(("=a", "b"), ("=a", "b"))

    result = clean_table(table, CleaningOptions())

    assert result.table.rows == (("'=a", "b"),)
    assert result.report.duplicates_removed == 1
    assert result.report.formula_escaped_cells == 1


def test_each_rule_can_be_disabled_independently() -> None:
    options = CleaningOptions(
        trim_values=False,
        normalize_empty_values=False,
        remove_exact_duplicates=False,
    )
    table = make_table((" N/A ", "x"), (" N/A ", "x"))

    result = clean_table(table, options)

    assert result.table.rows == ((" N/A ", "x"), (" N/A ", "x"))
    assert result.report.duplicates_removed == 0
    assert result.report.cells_modified == 0


def test_header_only_file_produces_an_empty_export() -> None:
    result = clean_table(make_table(), CleaningOptions())

    assert result.table.rows == ()
    assert result.table.headers == ("nom", "ville")
    assert result.report.rows_in == 0
    assert result.report.rows_out == 0


def test_rows_without_header_are_exported_without_one() -> None:
    result = clean_table(make_table(("1", "2"), headers=None), CleaningOptions())

    assert result.table.headers is None
    assert result.table.rows == (("1", "2"),)


def test_row_limit_is_enforced_by_the_pipeline() -> None:
    rows = tuple(("x", str(index)) for index in range(MAX_DATA_ROWS + 1))

    with pytest.raises(DomainError) as info:
        clean_table(Table(headers=("a", "b"), rows=rows), CleaningOptions())

    assert info.value.code == "ROW_LIMIT_EXCEEDED"
    assert info.value.kind is ErrorKind.PAYLOAD_TOO_LARGE
