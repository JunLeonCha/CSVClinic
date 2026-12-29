"""Dépendances FastAPI : conteneur, session, protection CSRF et contexte d'appel (Principal)."""

from __future__ import annotations

import hmac
from typing import Annotated, Final

from fastapi import Depends, Request

from csvclinic.application.access import Principal
from csvclinic.application.identity_use_cases import SessionView
from csvclinic.bootstrap import Container
from csvclinic.domain.errors import DomainError, ErrorKind

COOKIE_NAME: Final = "csvclinic_session"
CSRF_HEADER: Final = "X-CSRF-Token"
_UNSAFE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def get_session_view(request: Request, container: ContainerDep) -> SessionView:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise DomainError(ErrorKind.UNAUTHENTICATED, "SESSION_REQUIRED", "Connexion requise.")
    return container.get_current_session.execute(token)


SessionDep = Annotated[SessionView, Depends(get_session_view)]


def require_csrf(request: Request, session: SessionDep) -> None:
    """Méthodes non sûres : le jeton CSRF de la session doit être renvoyé dans un en-tête."""
    if request.method not in _UNSAFE_METHODS:
        return
    sent = request.headers.get(CSRF_HEADER, "")
    if not sent or not hmac.compare_digest(sent.encode("utf-8"), session.csrf_token.encode()):
        raise DomainError(ErrorKind.FORBIDDEN, "CSRF_INVALID", "Jeton CSRF manquant ou invalide.")


def get_principal(session: SessionDep) -> Principal:
    return Principal(user_id=session.user.id, membership=session.membership)


PrincipalDep = Annotated[Principal, Depends(get_principal)]
