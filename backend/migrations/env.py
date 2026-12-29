"""Environnement Alembic : URL issue de `DATABASE_URL` ou de `sqlalchemy.url`."""

from __future__ import annotations

from alembic import context

from csvclinic.infrastructure.persistence.database import create_database_engine
from csvclinic.infrastructure.persistence.models import Base
from csvclinic.infrastructure.settings import Settings

config = context.config
target_metadata = Base.metadata


def _database_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    return configured if configured else Settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_database_engine(_database_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
