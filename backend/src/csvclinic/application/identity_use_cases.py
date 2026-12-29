"""Use cases d'identité : inscription, connexion, lecture et fin de session."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from csvclinic.application.policies import AuthPolicy
from csvclinic.application.ports import (
    Clock,
    IdGenerator,
    PasswordHasher,
    RateLimiter,
    SessionTokens,
    UnitOfWork,
    UnitOfWorkFactory,
)
from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.identity.entities import AuthSession, User
from csvclinic.domain.identity.value_objects import Email, ensure_password_policy
from csvclinic.domain.workspace.entities import Membership, Workspace
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role

_LOGIN_WINDOW = timedelta(minutes=15)


@dataclass(frozen=True)
class SessionView:
    user: User
    membership: Membership | None
    workspace: Workspace | None
    csrf_token: str


@dataclass(frozen=True)
class IssuedSession:
    token: str  # jeton brut, à placer dans le cookie ; jamais stocké tel quel
    view: SessionView


def _unauthenticated() -> DomainError:
    return DomainError(
        ErrorKind.UNAUTHENTICATED,
        "SESSION_INVALID",
        "Session absente ou expirée. Veuillez vous reconnecter.",
    )


def _open_session(
    *,
    uow: UnitOfWork,
    tokens: SessionTokens,
    policy: AuthPolicy,
    user: User,
    membership: Membership | None,
    workspace: Workspace | None,
    now: datetime,
) -> IssuedSession:
    token = tokens.new_token()
    session = AuthSession(
        id=tokens.fingerprint(token),
        user_id=user.id,
        csrf_token=tokens.new_token(),
        expires_at=now + policy.session_ttl,
    )
    uow.sessions.add(session)
    view = SessionView(user, membership, workspace, session.csrf_token)
    return IssuedSession(token=token, view=view)


class RegisterUser:
    """Crée un compte, son espace personnel (rôle administrateur) et ouvre une session."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        hasher: PasswordHasher,
        tokens: SessionTokens,
        ids: IdGenerator,
        clock: Clock,
        policy: AuthPolicy,
        default_retention: RetentionPolicy,
    ) -> None:
        self._uow_factory = uow_factory
        self._hasher = hasher
        self._tokens = tokens
        self._ids = ids
        self._clock = clock
        self._policy = policy
        self._default_retention = default_retention

    def execute(self, *, email: str, password: str) -> IssuedSession:
        parsed_email = Email.parse(email)
        ensure_password_policy(password)
        password_hash = self._hasher.hash(password)
        now = self._clock.now()
        with self._uow_factory() as uow:
            if uow.users.get_by_email(parsed_email) is not None:
                raise DomainError(
                    ErrorKind.CONFLICT,
                    "EMAIL_ALREADY_REGISTERED",
                    "Un compte existe déjà avec cette adresse.",
                    field="email",
                )
            user = User(self._ids.new_id(), parsed_email, password_hash, now)
            workspace = Workspace(
                id=self._ids.new_id(),
                name=f"Espace de {parsed_email.local_part}",
                retention=self._default_retention,
                created_at=now,
            )
            membership = Membership(workspace.id, user.id, Role.ADMIN)
            uow.users.add(user)
            uow.workspaces.add(workspace)
            uow.workspaces.add_membership(membership, joined_at=now)
            issued = _open_session(
                uow=uow,
                tokens=self._tokens,
                policy=self._policy,
                user=user,
                membership=membership,
                workspace=workspace,
                now=now,
            )
            uow.commit()
        return issued


class AuthenticateUser:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        hasher: PasswordHasher,
        tokens: SessionTokens,
        clock: Clock,
        rate_limiter: RateLimiter,
        policy: AuthPolicy,
    ) -> None:
        self._uow_factory = uow_factory
        self._hasher = hasher
        self._tokens = tokens
        self._clock = clock
        self._rate_limiter = rate_limiter
        self._policy = policy
        # Vérifie un mot de passe factice quand le compte n'existe pas : temps de réponse homogène.
        self._unknown_user_hash = hasher.hash(tokens.new_token())

    def execute(self, *, email: str, password: str) -> IssuedSession:
        invalid = DomainError(
            ErrorKind.UNAUTHENTICATED,
            "INVALID_CREDENTIALS",
            "E-mail ou mot de passe incorrect.",
        )
        try:
            parsed_email = Email.parse(email)
        except DomainError as error:
            raise invalid from error
        self._rate_limiter.hit(
            f"login:{parsed_email.value}",
            limit=self._policy.login_rate_limit,
            window=_LOGIN_WINDOW,
        )
        now = self._clock.now()
        with self._uow_factory() as uow:
            user = uow.users.get_by_email(parsed_email)
            hashed = user.password_hash if user is not None else self._unknown_user_hash
            password_ok = self._hasher.verify(password, hashed)
            if user is None or not password_ok:
                raise invalid
            membership = uow.workspaces.get_membership(user.id)
            workspace = (
                uow.workspaces.get(membership.workspace_id) if membership is not None else None
            )
            issued = _open_session(
                uow=uow,
                tokens=self._tokens,
                policy=self._policy,
                user=user,
                membership=membership,
                workspace=workspace,
                now=now,
            )
            uow.commit()
        return issued


class EndSession:
    def __init__(self, *, uow_factory: UnitOfWorkFactory, tokens: SessionTokens) -> None:
        self._uow_factory = uow_factory
        self._tokens = tokens

    def execute(self, token: str) -> None:
        with self._uow_factory() as uow:
            uow.sessions.delete(self._tokens.fingerprint(token))
            uow.commit()


class GetCurrentSession:
    def __init__(
        self, *, uow_factory: UnitOfWorkFactory, tokens: SessionTokens, clock: Clock
    ) -> None:
        self._uow_factory = uow_factory
        self._tokens = tokens
        self._clock = clock

    def execute(self, token: str) -> SessionView:
        now = self._clock.now()
        fingerprint = self._tokens.fingerprint(token)
        with self._uow_factory() as uow:
            session = uow.sessions.get(fingerprint)
            if session is None:
                raise _unauthenticated()
            if not session.is_active_at(now):
                uow.sessions.delete(fingerprint)
                uow.commit()
                raise _unauthenticated()
            user = uow.users.get(session.user_id)
            if user is None:
                raise _unauthenticated()
            membership = uow.workspaces.get_membership(user.id)
            workspace = (
                uow.workspaces.get(membership.workspace_id) if membership is not None else None
            )
            return SessionView(user, membership, workspace, session.csrf_token)
