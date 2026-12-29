"""Codec pandas en morceaux : lecture stricte en texte, erreurs lisibles, sortie avec BOM."""

from __future__ import annotations

import io

import pytest

from csvclinic.domain.errors import DomainError
from csvclinic.infrastructure.csv_codec import PandasTableCodec

codec = PandasTableCodec()


def chunks(data: bytes, *, chunk_rows: int = 100, delimiter: str = ","):  # type: ignore[no-untyped-def]
    return list(codec.iter_chunks(io.BytesIO(data), delimiter=delimiter, chunk_rows=chunk_rows))


def flat(data: bytes, *, chunk_rows: int = 100, delimiter: str = ",") -> list[tuple[str, ...]]:
    return [
        row for chunk in chunks(data, chunk_rows=chunk_rows, delimiter=delimiter) for row in chunk
    ]


def test_cells_are_read_as_text_without_type_inference() -> None:
    rows = flat(b"code,montant,vide\n007,1.50,\n1e3,-0,NA\n")

    assert rows == [("code", "montant", "vide"), ("007", "1.50", ""), ("1e3", "-0", "NA")]


def test_empty_cells_and_null_markers_are_kept_as_written() -> None:
    rows = flat(b"a,b,c\n,N/A,null\n")

    assert rows[1] == ("", "N/A", "null")


def test_the_utf8_bom_is_not_part_of_the_first_cell() -> None:
    rows = flat("﻿nom,ville\nÉlise,Québec\n".encode())

    assert rows[0] == ("nom", "ville")
    assert rows[1] == ("Élise", "Québec")


def test_records_are_split_into_chunks_of_the_requested_size() -> None:
    data = b"a,b\n" + b"".join(f"{index},x\n".encode() for index in range(10))

    sizes = [len(chunk) for chunk in chunks(data, chunk_rows=4)]

    assert sizes == [4, 4, 3]


def test_blank_lines_are_skipped() -> None:
    assert flat(b"a,b\n\n1,2\n\n3,4\n") == [("a", "b"), ("1", "2"), ("3", "4")]


def test_quoted_fields_may_contain_delimiters_and_newlines() -> None:
    rows = flat(b'nom,note\n"Dupont, Jean","ligne 1\nligne 2"\n')

    assert rows[1] == ("Dupont, Jean", "ligne 1\nligne 2")


def test_semicolon_files_use_the_given_delimiter() -> None:
    assert flat(b"id;score\n1;12,5\n", delimiter=";") == [("id", "score"), ("1", "12,5")]


def test_a_short_row_is_detected_even_in_a_later_chunk() -> None:  # CA-03
    data = b"a,b,c\n" + b"1,2,3\n" * 5 + b"4,5\n"

    with pytest.raises(DomainError) as info:
        chunks(data, chunk_rows=2)

    assert info.value.code == "MALFORMED_CSV"
    assert info.value.message.startswith("Ligne 7 : nombre de colonnes incohérent")


def test_a_long_row_is_a_readable_malformed_error() -> None:
    with pytest.raises(DomainError) as info:
        chunks(b"a,b\n1,2\n3,4,5\n6,7\n")

    assert info.value.code == "MALFORMED_CSV"


def test_invalid_utf8_is_reported_as_an_encoding_error() -> None:
    with pytest.raises(DomainError) as info:
        chunks(b"a,b\n\xff,2\n")

    assert info.value.code == "INVALID_ENCODING"


def test_a_header_only_file_yields_one_record() -> None:
    assert flat(b"nom,ville\n") == [("nom", "ville")]


def test_encode_rows_quotes_only_what_needs_it() -> None:
    data = codec.encode_rows([("Dupont; Jean", "ok"), ("Élise, V.", "")], delimiter=";")

    assert data.decode("utf-8") == '"Dupont; Jean";ok\nÉlise, V.;\n'


def test_the_output_starts_with_a_utf8_bom() -> None:
    assert codec.begin_output() == b"\xef\xbb\xbf"
