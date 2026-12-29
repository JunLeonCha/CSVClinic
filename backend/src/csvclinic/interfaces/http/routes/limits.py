"""Limites d'import publiées pour l'interface : le navigateur valide avec les mêmes seuils."""

from __future__ import annotations

from fastapi import APIRouter

from csvclinic.interfaces.http.dependencies import ContainerDep
from csvclinic.interfaces.http.schemas import LimitsOut

router = APIRouter(prefix="/limits", tags=["limits"])


@router.get("", response_model=LimitsOut)
def get_limits(container: ContainerDep) -> LimitsOut:
    return LimitsOut(
        max_upload_bytes=container.settings.max_upload_bytes,
        max_data_rows=container.settings.max_data_rows,
    )
