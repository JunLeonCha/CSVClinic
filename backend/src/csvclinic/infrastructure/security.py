"""Sécurité : hachage des mots de passe (scrypt) et jetons de session (HMAC)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Final

_SCHEME: Final = "scrypt"
_N: Final = 2**14
_R: Final = 8
_P: Final = 1
_SALT_BYTES: Final = 16
_KEY_BYTES: Final = 32


class ScryptPasswordHasher:
    def hash(self, raw_password: str) -> str:
        salt = secrets.token_bytes(_SALT_BYTES)
        digest = hashlib.scrypt(
            raw_password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=_KEY_BYTES
        )
        parts = [_SCHEME, str(_N), str(_R), str(_P), _b64(salt), _b64(digest)]
        return "$".join(parts)

    def verify(self, raw_password: str, hashed: str) -> bool:
        try:
            scheme, n, r, p, salt_b64, digest_b64 = hashed.split("$")
            expected = base64.b64decode(digest_b64)
            candidate = hashlib.scrypt(
                raw_password.encode("utf-8"),
                salt=base64.b64decode(salt_b64),
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=len(expected),
            )
        except ValueError:
            return False
        return scheme == _SCHEME and hmac.compare_digest(candidate, expected)


class HmacSessionTokens:
    """Jetons de session aléatoires. Seule leur empreinte HMAC est stockée."""

    def __init__(self, secret: bytes) -> None:
        self._secret = secret

    def new_token(self) -> str:
        return secrets.token_urlsafe(32)

    def fingerprint(self, token: str) -> str:
        return hmac.new(self._secret, token.encode("utf-8"), hashlib.sha256).hexdigest()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
