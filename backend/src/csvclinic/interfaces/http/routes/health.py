"""Sondes de santé : liveness (processus vivant) et readiness (base joignable)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from csvclinic.interfaces.http.dependencies import ContainerDep

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", response_model=None)
def ready(container: ContainerDep) -> dict[str, object] | JSONResponse:
    if container.is_ready():
        return {"status": "ready", "checks": {"database": "ok"}}
    return JSONResponse(
        status_code=503,
        content={"status": "unavailable", "checks": {"database": "failed"}},
        headers={"Retry-After": "5"},
    )
