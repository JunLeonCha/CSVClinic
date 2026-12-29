"""Options de nettoyage choisies par l'utilisateur au lancement d'un job (figées ensuite)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CleaningOptions:
    trim_values: bool = True
    normalize_empty_values: bool = True
    remove_exact_duplicates: bool = True
    # None : en-tête détecté automatiquement lors de l'import.
    has_header: bool | None = None
