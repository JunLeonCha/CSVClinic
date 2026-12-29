"""Stockage local des fichiers, hors webroot. Les clés sont générées par le serveur.

Toutes les opérations sont en flux : un fichier n'est jamais chargé entièrement en mémoire.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Final
from uuid import uuid4

from csvclinic.application.ports import StorageError, StoredObjectMissingError

_KEY_PATTERN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*")
_BLOCK_BYTES: Final = 1024 * 1024


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @contextmanager
    def open_write(self, key: str) -> Iterator[BinaryIO]:
        path = self._resolve(key)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle = temporary.open("wb")
        except OSError as error:
            raise StorageError("Écriture du fichier impossible.") from error
        try:
            with handle:
                yield handle
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except BaseException as error:
            temporary.unlink(missing_ok=True)
            if isinstance(error, OSError):
                raise StorageError("Écriture du fichier impossible.") from error
            raise

    @contextmanager
    def open_read(self, key: str) -> Iterator[BinaryIO]:
        path = self._resolve(key)
        try:
            handle = path.open("rb")
        except FileNotFoundError as error:
            raise StoredObjectMissingError(key) from error
        except OSError as error:
            raise StorageError("Lecture du fichier impossible.") from error
        with handle:
            yield handle

    def size(self, key: str) -> int:
        path = self._resolve(key)
        try:
            return path.stat().st_size
        except FileNotFoundError as error:
            raise StoredObjectMissingError(key) from error
        except OSError as error:
            raise StorageError("Lecture du fichier impossible.") from error

    def sha256(self, key: str) -> str:
        digest = hashlib.sha256()
        with self.open_read(key) as handle:
            while block := handle.read(_BLOCK_BYTES):
                digest.update(block)
        return digest.hexdigest()

    def delete_folder(self, folder: str) -> None:
        path = self._resolve(folder)
        try:
            shutil.rmtree(path)
        except FileNotFoundError:
            return
        except OSError as error:
            raise StorageError("Suppression du fichier impossible.") from error

    def _resolve(self, key: str) -> Path:
        if not _KEY_PATTERN.fullmatch(key) or ".." in key.split("/"):
            raise StorageError("Clé de stockage invalide.")
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise StorageError("Clé de stockage hors du répertoire autorisé.")
        return path
