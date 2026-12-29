"""Adaptateur CSV : lecture en morceaux avec pandas (tout en texte), écriture avec le module csv.

Le moteur Python de pandas est utilisé pour sa seule capacité utile ici : il marque en `NaN` les
cellules absentes d'une ligne trop courte, alors qu'une cellule vide reste une chaîne vide. Les
lignes trop longues font échouer la lecture (ParserError). Les deux cas deviennent des erreurs
MALFORMED_CSV lisibles.

Dans un morceau, pandas signale la première anomalie qu'il rencontre : une ligne trop longue
peut donc être signalée avant une ligne trop courte située plus haut dans le même morceau. Le
message désigne toujours une ligne réellement fautive.
"""

from __future__ import annotations

import codecs
import csv
import io
import re
from collections.abc import Iterator, Sequence
from typing import BinaryIO, Final

import pandas as pd

from csvclinic.domain.cleaning.table import Row
from csvclinic.domain.errors import DomainError, ErrorKind

_FIELD_COUNT: Final = re.compile(r"Expected (\d+) fields? in line (\d+), saw (\d+)")
_UNCLOSED_QUOTE: Final = re.compile(r"EOF inside string starting (?:at )?(?:row|line) (\d+)")


class PandasTableCodec:
    def iter_chunks(
        self,
        source: BinaryIO,
        *,
        delimiter: str,
        chunk_rows: int,
    ) -> Iterator[list[Row]]:
        try:
            yield from self._read_chunks(source, delimiter=delimiter, chunk_rows=chunk_rows)
        except pd.errors.EmptyDataError:
            return
        except pd.errors.ParserError as error:
            raise _malformed(str(error)) from error
        except UnicodeDecodeError as error:
            raise DomainError(
                ErrorKind.VALIDATION,
                "INVALID_ENCODING",
                "Encodage non pris en charge : UTF-8 ou UTF-8 avec BOM attendu.",
            ) from error

    def encode_rows(self, rows: Sequence[Row], *, delimiter: str) -> bytes:
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
        writer.writerows(rows)
        return buffer.getvalue().encode("utf-8")

    def begin_output(self) -> bytes:
        # BOM UTF-8 : Excel ouvre ainsi le fichier sans deviner l'encodage.
        return codecs.BOM_UTF8

    def _read_chunks(
        self,
        source: BinaryIO,
        *,
        delimiter: str,
        chunk_rows: int,
    ) -> Iterator[list[Row]]:
        # na_values vide : une cellule vide reste "" ; seules les cellules absentes deviennent NaN.
        reader = pd.read_csv(
            source,
            sep=delimiter,
            header=None,
            dtype=str,
            keep_default_na=False,
            na_values=[],
            na_filter=True,
            skip_blank_lines=True,
            chunksize=chunk_rows,
            encoding="utf-8-sig",
            engine="python",
        )
        records_before = 0
        for frame in reader:
            missing = frame.isna().any(axis=1).to_numpy()
            if missing.any():
                record = records_before + int(missing.argmax()) + 1
                raise DomainError(
                    ErrorKind.VALIDATION,
                    "MALFORMED_CSV",
                    f"Ligne {record} : nombre de colonnes incohérent "
                    f"({frame.shape[1]} colonnes attendues). "
                    "Vérifiez le délimiteur et les guillemets.",
                )
            rows: list[Row] = [tuple(row) for row in frame.itertuples(index=False, name=None)]
            records_before += len(rows)
            yield rows


def _malformed(message: str) -> DomainError:
    field_count = _FIELD_COUNT.search(message)
    if field_count is not None:
        expected, line, saw = field_count.groups()
        text = (
            f"Ligne {line} : {saw} champs trouvés, {expected} attendus. "
            "Vérifiez le délimiteur et les guillemets."
        )
    elif (unclosed := _UNCLOSED_QUOTE.search(message)) is not None:
        text = f"Guillemets non fermés à partir de la ligne {unclosed.group(1)}."
    else:
        text = "Structure CSV invalide."
    return DomainError(ErrorKind.VALIDATION, "MALFORMED_CSV", text)
