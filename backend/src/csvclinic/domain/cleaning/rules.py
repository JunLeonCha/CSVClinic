"""Règles de nettoyage pures (CV-03, CV-04, CV-08). Le pipeline en fixe l'ordre."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.table import Row

# CV-04 : comparées après trim et sans tenir compte de la casse.
EMPTY_MARKERS: Final = frozenset({"", "n/a", "null"})
# CV-08 : préfixes qu'un tableur interpréterait comme formule.
FORMULA_TRIGGERS: Final = ("=", "+", "-", "@")
FORMULA_GUARD: Final = "'"
_LEADING_BLANKS: Final = " \t\r\n"


def is_empty_marker(value: str) -> bool:
    return value.strip().casefold() in EMPTY_MARKERS


def normalize_cell(value: str, options: CleaningOptions) -> str:
    result = value.strip() if options.trim_values else value
    if options.normalize_empty_values and is_empty_marker(result):
        return ""
    return result


def normalize_row(row: Row, options: CleaningOptions) -> tuple[Row, int]:
    """Retourne la ligne normalisée et le nombre de cellules qui ont changé."""
    normalized = tuple(normalize_cell(cell, options) for cell in row)
    changed = sum(1 for before, after in zip(row, normalized, strict=True) if before != after)
    return normalized, changed


def remove_exact_duplicates(rows: Sequence[tuple[Row, int]]) -> list[tuple[Row, int]]:
    """Garde la première occurrence de chaque ligne, dans l'ordre d'origine (CV-03)."""
    seen: set[Row] = set()
    kept: list[tuple[Row, int]] = []
    for row, changed in rows:
        if row not in seen:
            seen.add(row)
            kept.append((row, changed))
    return kept


def escape_formula(cell: str) -> tuple[str, bool]:
    """Neutralise une cellule qui commencerait par une formule (CV-08)."""
    if cell.lstrip(_LEADING_BLANKS).startswith(FORMULA_TRIGGERS):
        return FORMULA_GUARD + cell, True
    return cell, False


def escape_row(row: Row) -> tuple[Row, int]:
    escaped = [escape_formula(cell) for cell in row]
    return tuple(value for value, _ in escaped), sum(1 for _, hit in escaped if hit)
