"""Limiteur de débit en mémoire (fenêtre glissante). Par instance : voir les limites du README."""

from __future__ import annotations

import threading
from collections import deque
from datetime import datetime, timedelta

from csvclinic.application.ports import Clock
from csvclinic.domain.errors import DomainError, ErrorKind


class InMemoryRateLimiter:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._hits: dict[str, deque[datetime]] = {}
        self._lock = threading.Lock()

    def hit(self, bucket: str, *, limit: int, window: timedelta) -> None:
        now = self._clock.now()
        with self._lock:
            hits = self._hits.setdefault(bucket, deque())
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = int((hits[0] + window - now).total_seconds()) + 1
                raise DomainError(
                    ErrorKind.RATE_LIMITED,
                    "RATE_LIMITED",
                    "Trop de tentatives. Réessayez plus tard.",
                    details={"retryAfterSeconds": retry_after},
                )
            hits.append(now)
