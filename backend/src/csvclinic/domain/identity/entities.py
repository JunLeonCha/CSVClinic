"""Entités de l'identité : utilisateur et session d'authentification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from csvclinic.domain.identity.value_objects import Email


@dataclass
class User:
    id: UUID
    email: Email
    password_hash: str
    created_at: datetime


@dataclass(frozen=True)
class AuthSession:
    """Session serveur. `id` est une empreinte du jeton : le jeton brut n'est jamais stocké."""

    id: str
    user_id: UUID
    csrf_token: str
    expires_at: datetime

    def is_active_at(self, now: datetime) -> bool:
        return now < self.expires_at
