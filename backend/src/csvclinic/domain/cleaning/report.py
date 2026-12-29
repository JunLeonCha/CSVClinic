"""Rapport de nettoyage (CV-05) : compteurs avant/après, reproductibles pour un même job."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CleaningReport:
    rows_in: int
    rows_out: int
    duplicates_removed: int
    cells_modified: int
    formula_escaped_cells: int
    error_count: int = 0
