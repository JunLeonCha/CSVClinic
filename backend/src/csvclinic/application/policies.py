"""Paramètres opérationnels injectés dans les use cases (issus de la configuration)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class AuthPolicy:
    session_ttl: timedelta
    login_rate_limit: int  # tentatives par adresse e-mail sur 15 minutes


@dataclass(frozen=True)
class UploadPolicy:
    max_bytes: int  # CV-01 : taille maximale d'un import
    upload_rate_limit: int  # imports par utilisateur et par heure
    max_rows: int  # CV-01 : lignes de données maximum


@dataclass(frozen=True)
class ProcessingPolicy:
    lease: timedelta  # durée de réservation d'un job par un worker
    max_attempts: int  # tentatives bornées après crash (reprise)
    max_rows: int  # lignes de données maximum, en-tête exclu
    chunk_rows: int  # taille d'un morceau traité en mémoire
