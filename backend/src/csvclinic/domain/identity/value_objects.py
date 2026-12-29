"""Value objects de l'identité : adresse e-mail normalisée et politique de mot de passe."""

from __future__ import annotations

import re
from dataclasses import dataclass

from csvclinic.domain.errors import DomainError, ErrorKind

MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@dataclass(frozen=True)
class Email:
    value: str

    @classmethod
    def parse(cls, raw: str) -> Email:
        normalized = raw.strip().lower()
        if len(normalized) > MAX_EMAIL_LENGTH or not _EMAIL_PATTERN.fullmatch(normalized):
            raise DomainError(
                ErrorKind.VALIDATION, "INVALID_EMAIL", "Adresse e-mail invalide.", field="email"
            )
        return cls(normalized)

    @property
    def local_part(self) -> str:
        return self.value.split("@", 1)[0]

    def __str__(self) -> str:
        return self.value


def ensure_password_policy(raw: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(raw) <= MAX_PASSWORD_LENGTH:
        raise DomainError(
            ErrorKind.VALIDATION,
            "WEAK_PASSWORD",
            f"Le mot de passe doit contenir entre {MIN_PASSWORD_LENGTH} et "
            f"{MAX_PASSWORD_LENGTH} caractères.",
            field="password",
        )
