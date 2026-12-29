"""Pipeline de nettoyage en flux.

Les règles (fonctions pures de `rules`) s'appliquent morceau par morceau. La mémoire ne dépend
donc que de la taille d'un morceau, à une exception près : l'index des doublons retient une
empreinte par ligne distincte. Il peut vivre hors mémoire (voir `SeenRows`).

Ordre des transformations, figé et testé :
1. Trim des cellules (en-tête et données), si activé.
2. Harmonisation des valeurs vides, si activée, après trim.
3. Déduplication stricte sur les lignes normalisées, si activée. La première occurrence reste.
4. Comptage : cellules modifiées sur les seules lignes conservées.
5. Échappement CV-08 à l'export, qui n'influence ni le dédoublonnage ni les compteurs de lignes.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from csvclinic.domain.cleaning.csv_format import DEFAULT_MAX_DATA_ROWS
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.cleaning.rules import escape_row, normalize_row
from csvclinic.domain.cleaning.table import Row, Table
from csvclinic.domain.errors import DomainError, ErrorKind


class SeenRows(Protocol):
    def add(self, fingerprint: bytes) -> bool:
        """Retient l'empreinte. Retourne False si elle était déjà connue (doublon)."""
        ...


class InMemorySeenRows:
    def __init__(self) -> None:
        self._fingerprints: set[bytes] = set()

    def add(self, fingerprint: bytes) -> bool:
        if fingerprint in self._fingerprints:
            return False
        self._fingerprints.add(fingerprint)
        return True


def fingerprint(row: Row) -> bytes:
    """Empreinte d'une ligne normalisée. BLAKE2b 128 bits, cellules préfixées par leur longueur."""
    digest = hashlib.blake2b(digest_size=16)
    for cell in row:
        encoded = cell.encode("utf-8")
        digest.update(len(encoded).to_bytes(4, "big"))
        digest.update(encoded)
    return digest.digest()


class StreamingCleaner:
    def __init__(
        self,
        options: CleaningOptions,
        *,
        max_rows: int = DEFAULT_MAX_DATA_ROWS,
        seen: SeenRows | None = None,
    ) -> None:
        self._options = options
        self._max_rows = max_rows
        self._seen: SeenRows = seen if seen is not None else InMemorySeenRows()
        self._rows_in = 0
        self._rows_out = 0
        self._duplicates_removed = 0
        self._cells_modified = 0
        self._formula_escaped = 0

    def clean_headers(self, headers: Row) -> Row:
        # Les en-têtes ne subissent que le trim : une colonne « null » reste nommée « null ».
        trimmed = tuple(cell.strip() for cell in headers) if self._options.trim_values else headers
        exported, hits = escape_row(trimmed)
        self._formula_escaped += hits
        return exported

    def clean_rows(self, rows: Sequence[Row]) -> list[Row]:
        exported: list[Row] = []
        for row in rows:
            self._rows_in += 1
            if self._rows_in > self._max_rows:
                raise DomainError(
                    ErrorKind.PAYLOAD_TOO_LARGE,
                    "ROW_LIMIT_EXCEEDED",
                    f"Le fichier dépasse {self._max_rows} lignes de données.",
                )
            normalized, changed = normalize_row(row, self._options)
            if self._options.remove_exact_duplicates and not self._seen.add(
                fingerprint(normalized)
            ):
                self._duplicates_removed += 1
                continue
            self._rows_out += 1
            self._cells_modified += changed
            escaped, hits = escape_row(normalized)
            self._formula_escaped += hits
            exported.append(escaped)
        return exported

    @property
    def report(self) -> CleaningReport:
        return CleaningReport(
            rows_in=self._rows_in,
            rows_out=self._rows_out,
            duplicates_removed=self._duplicates_removed,
            cells_modified=self._cells_modified,
            formula_escaped_cells=self._formula_escaped,
        )


@dataclass(frozen=True)
class CleaningResult:
    table: Table
    report: CleaningReport


def clean_table(
    table: Table,
    options: CleaningOptions,
    *,
    max_rows: int = DEFAULT_MAX_DATA_ROWS,
) -> CleaningResult:
    """Nettoie une table entière en un seul morceau (utile aux petits fichiers et aux tests)."""
    cleaner = StreamingCleaner(options, max_rows=max_rows)
    headers = cleaner.clean_headers(table.headers) if table.headers is not None else None
    rows = tuple(cleaner.clean_rows(table.rows))
    return CleaningResult(table=Table(headers=headers, rows=rows), report=cleaner.report)
