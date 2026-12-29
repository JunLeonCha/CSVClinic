"""Format CSV : contrôle en flux (CV-02, CV-01), délimiteur et en-tête."""

from __future__ import annotations

import pytest

from csvclinic.domain.cleaning.csv_format import (
    DEFAULT_MAX_DATA_ROWS,
    UploadScanner,
    detect_delimiter,
    detect_profile,
    looks_like_header,
)
from csvclinic.domain.errors import DomainError, ErrorKind


def scan(*blocks: bytes) -> UploadScanner:
    scanner = UploadScanner()
    for block in blocks:
        scanner.feed(block)
    scanner.finish()
    return scanner


def test_the_scanner_strips_the_bom_from_the_sample() -> None:
    assert scan(b"\xef\xbb\xbfnom,ville\n").sample == "nom,ville\n"


def test_the_scanner_accepts_multibyte_characters_split_across_blocks() -> None:
    data = "nom,ville\nÉlise,Québec\n".encode()
    # Découpe au milieu d'un caractère multi-octets : le décodeur incrémental doit recoller.
    cut = data.index("É".encode()) + 1

    scanner = scan(data[:cut], data[cut:])

    assert "Élise,Québec" in scanner.sample


def test_the_scanner_rejects_a_non_utf8_file() -> None:
    with pytest.raises(DomainError) as info:
        scan("nom,ville\nÉlise,Québec\n".encode("cp1252"))
    assert info.value.code == "INVALID_ENCODING"
    assert info.value.kind is ErrorKind.VALIDATION


def test_the_scanner_rejects_a_truncated_multibyte_sequence_at_the_end() -> None:
    truncated = "nom\nÉ".encode()[:-1]

    with pytest.raises(DomainError) as info:
        scan(truncated)
    assert info.value.code == "INVALID_ENCODING"


def test_the_scanner_rejects_binary_content() -> None:
    with pytest.raises(DomainError) as info:
        scan(b"a,b\x00\x01")
    assert info.value.code == "INVALID_FORMAT"


@pytest.mark.parametrize("data", [b"", b"\xef\xbb\xbf", b"\xef\xbb\xbf \n\n"])
def test_empty_or_blank_files_are_rejected(data: bytes) -> None:
    with pytest.raises(DomainError) as info:
        scan(data) if data else scan()
    assert info.value.code == "EMPTY_FILE"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a,b,c\n1,2,3", ","),
        ("a;b;c\n1;2;3", ";"),
        ("single\nvalue", ","),
        ("a,b;c\n", ","),  # égalité : la virgule l'emporte
    ],
)
def test_detect_delimiter_uses_first_record_width(text: str, expected: str) -> None:
    assert detect_delimiter(text) == expected


@pytest.mark.parametrize(
    ("first_record", "expected"),
    [
        (["nom", "ville"], True),
        (["12", "nom"], True),
        (["1", "2"], False),  # entièrement numérique : ce sont des données
        (["nom", ""], False),  # cellule vide
        (["a", "a"], False),  # doublon
        ([], False),
    ],
)
def test_looks_like_header(first_record: list[str], expected: bool) -> None:
    assert looks_like_header(first_record) is expected


def test_detect_profile_reads_delimiter_header_and_width_from_the_sample() -> None:
    draft = detect_profile("nom;ville;montant\nAlice;Paris;10\n")

    assert draft.delimiter == ";"
    assert draft.has_header is True
    assert draft.column_count == 3


def test_detect_profile_without_header() -> None:
    assert detect_profile("1,2\n3,4\n").has_header is False


def test_the_default_row_limit_is_the_documented_one() -> None:
    assert DEFAULT_MAX_DATA_ROWS == 100_000  # CV-01
