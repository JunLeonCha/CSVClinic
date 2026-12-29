"""Sécurité (scrypt, empreintes de session) et stockage local en flux (confinement, atomicité)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from csvclinic.application.ports import StorageError, StoredObjectMissingError
from csvclinic.infrastructure.security import HmacSessionTokens, ScryptPasswordHasher
from csvclinic.infrastructure.storage import LocalFileStorage


def test_password_hash_verifies_only_the_right_password() -> None:
    hasher = ScryptPasswordHasher()

    hashed = hasher.hash("mot-de-passe-long-1")

    assert hashed.startswith("scrypt$")
    assert "mot-de-passe" not in hashed
    assert hasher.verify("mot-de-passe-long-1", hashed) is True
    assert hasher.verify("mot-de-passe-long-2", hashed) is False


def test_two_hashes_of_the_same_password_differ_because_of_the_salt() -> None:
    hasher = ScryptPasswordHasher()

    assert hasher.hash("identique-12345") != hasher.hash("identique-12345")


@pytest.mark.parametrize("broken", ["", "scrypt$pas$assez", "md5$x$y$z$a$b", "scrypt$1$1$1$!!$!!"])
def test_malformed_hashes_never_verify(broken: str) -> None:
    assert ScryptPasswordHasher().verify("n'importe-quoi", broken) is False


def test_session_fingerprints_are_stable_and_keyed() -> None:
    tokens = HmacSessionTokens(b"secret-de-test")
    other = HmacSessionTokens(b"autre-secret")

    assert tokens.fingerprint("jeton") == tokens.fingerprint("jeton")
    assert tokens.fingerprint("jeton") != other.fingerprint("jeton")
    assert tokens.fingerprint("jeton") != "jeton"


def test_session_tokens_are_random_and_url_safe() -> None:
    tokens = HmacSessionTokens(b"secret-de-test")

    first, second = tokens.new_token(), tokens.new_token()

    assert first != second
    assert len(first) >= 40
    assert all(char.isalnum() or char in "-_" for char in first)


def test_a_written_file_can_be_read_back_in_full(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    data = b"nom\nAlice\n" * 1000

    with storage.open_write("job-1/input.csv") as sink:
        sink.write(data)

    with storage.open_read("job-1/input.csv") as source:
        assert source.read() == data
    assert storage.size("job-1/input.csv") == len(data)
    assert storage.sha256("job-1/input.csv") == hashlib.sha256(data).hexdigest()
    assert not list((tmp_path / "job-1").glob("*.tmp"))


def test_an_interrupted_write_leaves_no_file_behind(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    def interrupted_import() -> None:
        with storage.open_write("job-2/input.csv") as sink:
            sink.write(b"partiel")
            raise RuntimeError("l'import est refusé en cours de route")

    with pytest.raises(RuntimeError):
        interrupted_import()

    assert not (tmp_path / "job-2" / "input.csv").exists()
    assert not list((tmp_path / "job-2").glob("*.tmp"))


@pytest.mark.parametrize(
    "key",
    ["../evasion.csv", "job/../../evasion.csv", "/etc/passwd", "job//input.csv", "job/ input.csv"],
)
def test_keys_cannot_escape_the_storage_root(tmp_path: Path, key: str) -> None:
    storage = LocalFileStorage(tmp_path / "uploads")

    with pytest.raises(StorageError), storage.open_write(key) as sink:
        sink.write(b"x")
    assert not (tmp_path / "evasion.csv").exists()


def test_reading_a_missing_file_is_a_distinct_error(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(StoredObjectMissingError), storage.open_read("absent/input.csv"):
        pass
    with pytest.raises(StoredObjectMissingError):
        storage.size("absent/input.csv")


def test_deleting_a_folder_is_idempotent(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    with storage.open_write("job-3/input.csv") as sink:
        sink.write(b"a")

    storage.delete_folder("job-3")
    storage.delete_folder("job-3")

    assert not (tmp_path / "job-3").exists()
