"""Règles de nettoyage pures : valeurs vides (CV-04), doublons (CV-03), formules (CV-08)."""

from __future__ import annotations

import pytest

from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.rules import (
    escape_formula,
    normalize_cell,
    normalize_row,
    remove_exact_duplicates,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("N/A", ""),
        ("n/a", ""),
        ("null", ""),
        ("NULL", ""),
        ("  null  ", ""),
        ("", ""),
        ("NA", "NA"),  # hors liste documentée : conservé
        ("nullable", "nullable"),
    ],
)
def test_empty_markers_are_harmonized_case_insensitively(value: str, expected: str) -> None:
    assert normalize_cell(value, CleaningOptions()) == expected


def test_trim_removes_surrounding_whitespace() -> None:
    assert normalize_cell("  Alice \t", CleaningOptions()) == "Alice"


def test_trim_can_be_disabled() -> None:
    options = CleaningOptions(trim_values=False)

    assert normalize_cell("  Alice ", options) == "  Alice "


def test_empty_markers_can_be_kept() -> None:
    options = CleaningOptions(normalize_empty_values=False)

    assert normalize_cell("N/A", options) == "N/A"


def test_numbers_are_never_converted() -> None:
    options = CleaningOptions()

    assert normalize_cell("007", options) == "007"
    assert normalize_cell("1.50", options) == "1.50"
    assert normalize_cell("1e3", options) == "1e3"


def test_normalize_row_reports_how_many_cells_changed() -> None:
    normalized, changed = normalize_row(("  a ", "N/A", "b"), CleaningOptions())

    assert normalized == ("a", "", "b")
    assert changed == 2


def test_remove_exact_duplicates_keeps_first_occurrence_in_order() -> None:
    rows = [(("a",), 1), (("b",), 0), (("a",), 5)]

    kept = remove_exact_duplicates(rows)

    assert kept == [(("a",), 1), (("b",), 0)]


@pytest.mark.parametrize(
    ("cell", "guarded"),
    [
        ("=cmd", True),
        ("+1", True),
        ("-5", True),
        ("@SUM", True),
        ("  =x", True),
        ("\t-1", True),
        ("normal", False),
        ("", False),
        ("a=b", False),
        ("1-2", False),
    ],
)
def test_formula_triggers_are_guarded_for_spreadsheets(cell: str, guarded: bool) -> None:
    result, hit = escape_formula(cell)

    assert hit is guarded
    assert result == (f"'{cell}" if guarded else cell)
