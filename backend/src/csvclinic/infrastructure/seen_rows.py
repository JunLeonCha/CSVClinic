"""Index des doublons hors mémoire pour le traitement en flux.

Une base SQLite temporaire, sur disque, retient les empreintes des lignes déjà vues. Sa mémoire
vive reste bornée (page cache) quel que soit le nombre de lignes distinctes. Elle est supprimée
à la fermeture : aucune donnée utilisateur ne persiste au-delà du traitement.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from csvclinic.domain.cleaning.pipeline import SeenRows

_COMMIT_EVERY: int = 10_000


class _SqliteSeenRows:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._pending = 0

    def add(self, fingerprint: bytes) -> bool:
        cursor = self._connection.execute(
            "INSERT OR IGNORE INTO seen (fingerprint) VALUES (?)", (fingerprint,)
        )
        self._pending += 1
        if self._pending >= _COMMIT_EVERY:
            self._connection.commit()
            self._pending = 0
        return cursor.rowcount == 1


class SqliteSeenRowsStore:
    @contextmanager
    def open(self) -> Iterator[SeenRows]:
        # Chaîne vide : base temporaire sur disque, privée à cette connexion.
        connection = sqlite3.connect("")
        try:
            connection.execute("CREATE TABLE seen (fingerprint BLOB PRIMARY KEY) WITHOUT ROWID")
            yield _SqliteSeenRows(connection)
        finally:
            connection.close()
