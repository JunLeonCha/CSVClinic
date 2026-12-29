"""Routes d'authentification : inscription, connexion, session courante et déconnexion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from csvclinic.infrastructure.settings import Settings
from csvclinic.interfaces.http.dependencies import (
    COOKIE_NAME,
    ContainerDep,
    SessionDep,
    require_csrf,
)
from csvclinic.interfaces.http.schemas import LoginRequest, RegisterRequest, SessionOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


@router.post("/register", status_code=201, response_model=SessionOut)
def register(payload: RegisterRequest, response: Response, container: ContainerDep) -> SessionOut:
    issued = container.register_user.execute(email=payload.email, password=payload.password)
    _set_session_cookie(response, container.settings, issued.token)
    return SessionOut.from_view(issued.view)


@router.post("/login", response_model=SessionOut)
def login(payload: LoginRequest, response: Response, container: ContainerDep) -> SessionOut:
    issued = container.authenticate_user.execute(email=payload.email, password=payload.password)
    _set_session_cookie(response, container.settings, issued.token)
    return SessionOut.from_view(issued.view)


@router.get("/me", response_model=SessionOut)
def me(session: SessionDep) -> SessionOut:
    return SessionOut.from_view(session)


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
def logout(request: Request, container: ContainerDep) -> Response:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        container.end_session.execute(token)
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        secure=container.settings.cookie_secure,
        samesite="lax",
    )
    return response
