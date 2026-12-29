"""Table en mémoire : cellules textuelles uniquement, aucune inférence de type."""

from __future__ import annotations

from dataclasses import dataclass

Row = tuple[str, ...]


@dataclass(frozen=True)
class Table:
    headers: Row | None
    rows: tuple[Row, ...]

    @property
    def width(self) -> int:
        if self.headers is not None:
            return len(self.headers)
        return len(self.rows[0]) if self.rows else 0
