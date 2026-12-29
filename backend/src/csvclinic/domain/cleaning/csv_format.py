"""Format CSV : contrôle en flux à l'import (CV-02), délimiteur et en-tête.

Le fichier est reçu par blocs et contrôlé au passage : pas d'octet NUL, UTF-8 valide, contenu non
vide. Le profil (délimiteur, en-tête, nombre de colonnes) se déduit d'un échantillon de début de
fichier. Le comptage des lignes et la validation de structure se font ensuite en flux, dans la
couche infrastructure. Un fichier mal formé reste importable (CA-03) : son échec est constaté au
traitement, avec un message lisible.
"""

from __future__ import annotations

import codecs
import csv
import io
import re
from dataclasses import dataclass
from typing import Final

from csvclinic.domain.errors import DomainError, ErrorKind

DEFAULT_MAX_DATA_ROWS: Final = 100_000  # CV-01 : valeur par défaut, en-tête exclu
SUPPORTED_DELIMITERS: Final = (",", ";")  # CV-02
SAMPLE_CHARS: Final = 64 * 1024
_UTF8_BOM: Final = "﻿"
_NUMERIC_CELL: Final = re.compile(r"[+-]?\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class ProfileDraft:
    """Ce que l'échantillon révèle du fichier."""

    delimiter: str
    has_header: bool
    column_count: int


@dataclass(frozen=True)
class InputProfile:
    delimiter: str
    has_header: bool
    column_count: int
    # Nombre de lignes de données (en-tête exclu). None si le fichier n'a pas pu être compté.
    row_count: int | None


class UploadScanner:
    """Contrôle un fichier reçu par blocs, sans jamais le charger en entier."""

    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")()
        self._sample: list[str] = []
        self._sample_size = 0
        self._has_content = False
        self._at_start = True

    @property
    def sample(self) -> str:
        return "".join(self._sample)

    def feed(self, block: bytes) -> None:
        if b"\x00" in block:
            raise DomainError(
                ErrorKind.VALIDATION,
                "INVALID_FORMAT",
                "Le fichier semble binaire : un CSV texte est attendu.",
            )
        self._accept(self._decode(block, final=False))

    def finish(self) -> None:
        self._accept(self._decode(b"", final=True))
        if not self._has_content:
            raise DomainError(ErrorKind.VALIDATION, "EMPTY_FILE", "Le fichier est vide.")

    def _decode(self, block: bytes, *, final: bool) -> str:
        try:
            return self._decoder.decode(block, final=final)
        except UnicodeDecodeError as error:
            raise DomainError(
                ErrorKind.VALIDATION,
                "INVALID_ENCODING",
                "Encodage non pris en charge : UTF-8 ou UTF-8 avec BOM attendu.",
            ) from error

    def _accept(self, text: str) -> None:
        if self._at_start and text:
            text = text.removeprefix(_UTF8_BOM)
            self._at_start = False
        if not self._has_content and text.strip():
            self._has_content = True
        room = SAMPLE_CHARS - self._sample_size
        if room > 0 and text:
            kept = text[:room]
            self._sample.append(kept)
            self._sample_size += len(kept)


def detect_profile(sample: str) -> ProfileDraft:
    delimiter = detect_delimiter(sample)
    first = _first_record(sample, delimiter)
    return ProfileDraft(
        delimiter=delimiter,
        has_header=looks_like_header(first),
        column_count=len(first),
    )


def detect_delimiter(text: str) -> str:
    """Délimiteur dont le premier enregistrement compte le plus de champs. Égalité : virgule."""
    best_delimiter = SUPPORTED_DELIMITERS[0]
    best_width = 0
    for delimiter in SUPPORTED_DELIMITERS:
        width = len(_first_record(text, delimiter))
        if width > best_width:
            best_delimiter, best_width = delimiter, width
    return best_delimiter


def looks_like_header(first_record: list[str]) -> bool:
    """Heuristique : en-tête si toutes les cellules sont renseignées, uniques et non numériques."""
    cells = [cell.strip() for cell in first_record]
    if not cells or any(not cell for cell in cells):
        return False
    if len(set(cells)) != len(cells):
        return False
    return not all(_NUMERIC_CELL.fullmatch(cell) for cell in cells)


def _first_record(text: str, delimiter: str) -> list[str]:
    try:
        for record in csv.reader(io.StringIO(text), delimiter=delimiter):
            if record:
                return record
    except csv.Error:
        return []
    return []
