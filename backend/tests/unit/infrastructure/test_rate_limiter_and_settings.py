"""Limiteur de débit (fenêtre glissante) et configuration validée au démarrage."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from csvclinic.domain.errors import DomainError
from csvclinic.infrastructure.rate_limiter import InMemoryRateLimiter
from csvclinic.infrastructure.settings import Settings
from tests.fakes import FakeClock


def test_the_limiter_refuses_once_the_window_is_full_and_says_when_to_retry() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)
    window = timedelta(minutes=15)
    for _ in range(2):
        limiter.hit("login:alice", limit=2, window=window)

    with pytest.raises(DomainError) as info:
        limiter.hit("login:alice", limit=2, window=window)

    assert info.value.code == "RATE_LIMITED"
    assert 0 < info.value.details["retryAfterSeconds"] <= 15 * 60 + 1


def test_the_window_slides_and_frees_old_hits() -> None:
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)
    window = timedelta(minutes=15)
    limiter.hit("login:alice", limit=1, window=window)
    clock.advance(window)

    limiter.hit("login:alice", limit=1, window=window)


def test_buckets_are_independent() -> None:
    limiter = InMemoryRateLimiter(FakeClock())
    limiter.hit("login:alice", limit=1, window=timedelta(minutes=1))

    limiter.hit("login:bob", limit=1, window=timedelta(minutes=1))


def test_defaults_are_valid_and_match_the_documented_limits() -> None:
    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 10
    assert settings.max_upload_bytes == 10 * 1024 * 1024
    assert settings.default_retention_hours == 24
    assert settings.cookie_secure is False


def test_production_refuses_placeholder_secrets() -> None:
    with pytest.raises(ValidationError, match="change-me"):
        Settings(
            _env_file=None,
            app_env="production",
            session_secret="change-me",
            cookie_secure=True,
            database_url="postgresql+psycopg://app:fort@db:5432/csvclinic",
        )


def test_production_requires_secure_cookies() -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            _env_file=None,
            app_env="production",
            session_secret="secret-long-et-unique",
            cookie_secure=False,
            database_url="postgresql+psycopg://app:fort@db:5432/csvclinic",
        )


def test_retention_cannot_exceed_the_legal_maximum_of_24_hours() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, default_retention_hours=48)


def test_a_complete_production_configuration_is_accepted() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        session_secret="secret-long-et-unique",
        cookie_secure=True,
        database_url="postgresql+psycopg://app:fort@db:5432/csvclinic",
    )

    assert settings.app_env == "production"
