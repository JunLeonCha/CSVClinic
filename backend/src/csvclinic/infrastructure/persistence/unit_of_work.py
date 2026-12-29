"""Unit of Work SQLAlchemy : une transaction par use case, erreurs de base traduites."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from csvclinic.application.ports import (
    CleaningProfileRepository,
    CsvJobRepository,
    SessionRepository,
    UserRepository,
    WorkspaceRepository,
)
from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.infrastructure.persistence.repositories import (
    SqlCleaningProfileRepository,
    SqlCsvJobRepository,
    SqlSessionRepository,
    SqlUserRepository,
    SqlWorkspaceRepository,
)


class SqlAlchemyUnitOfWork:
    # Annotés avec les types des ports : les attributs de Protocol sont invariants.
    users: UserRepository
    sessions: SessionRepository
    workspaces: WorkspaceRepository
    jobs: CsvJobRepository
    profiles: CleaningProfileRepository

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> Self:
        session = self._session_factory()
        self._session = session
        self.users = SqlUserRepository(session)
        self.sessions = SqlSessionRepository(session)
        self.workspaces = SqlWorkspaceRepository(session)
        self.jobs = SqlCsvJobRepository(session)
        self.profiles = SqlCleaningProfileRepository(session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        session = self._session
        if session is None:
            return
        try:
            if exc is not None:
                session.rollback()
        finally:
            session.close()
            self._session = None
        if isinstance(exc, SQLAlchemyError):
            translated = _translate(exc)
            if translated is not None:
                raise translated from exc

    def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("commit() hors d'une transaction ouverte")
        try:
            self._session.commit()
        except SQLAlchemyError as error:
            translated = _translate(error)
            if translated is None:
                raise
            raise translated from error


def _translate(error: SQLAlchemyError) -> DomainError | None:
    if isinstance(error, IntegrityError):
        return DomainError(
            ErrorKind.CONFLICT,
            "CONFLICT",
            "Opération en conflit avec une modification concurrente. Réessayez.",
        )
    if isinstance(error, OperationalError):
        return DomainError(
            ErrorKind.UNAVAILABLE,
            "SERVICE_UNAVAILABLE",
            "Service temporairement indisponible. Réessayez dans quelques instants.",
        )
    return None
