"""Routes des profils de nettoyage et de leur historique de versions."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from csvclinic.interfaces.http.dependencies import ContainerDep, PrincipalDep, require_csrf
from csvclinic.interfaces.http.schemas import (
    PageOut,
    ProfileOut,
    ProfileVersionOut,
    ProfileWriteRequest,
)

router = APIRouter(prefix="/cleaning-profiles", tags=["cleaning-profiles"])
PageQuery = Annotated[int, Query(ge=1)]
PageSizeQuery = Annotated[int, Query(ge=1, le=100, alias="pageSize")]


@router.get("", response_model=PageOut[ProfileOut])
def list_profiles(
    principal: PrincipalDep,
    container: ContainerDep,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 20,
) -> PageOut[ProfileOut]:
    profiles, total = container.list_profiles.execute(
        principal, offset=(page - 1) * page_size, limit=page_size
    )
    return PageOut[ProfileOut](
        items=[ProfileOut.from_domain(profile) for profile in profiles],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "",
    status_code=201,
    response_model=ProfileOut,
    dependencies=[Depends(require_csrf)],
)
def create_profile(
    payload: ProfileWriteRequest, principal: PrincipalDep, container: ContainerDep
) -> ProfileOut:
    profile = container.create_profile.execute(
        principal, name=payload.name, options=payload.options.to_options()
    )
    return ProfileOut.from_domain(profile)


@router.get("/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: UUID, principal: PrincipalDep, container: ContainerDep) -> ProfileOut:
    return ProfileOut.from_domain(container.get_profile.execute(principal, profile_id=profile_id))


@router.patch("/{profile_id}", response_model=ProfileOut, dependencies=[Depends(require_csrf)])
def revise_profile(
    profile_id: UUID,
    payload: ProfileWriteRequest,
    principal: PrincipalDep,
    container: ContainerDep,
) -> ProfileOut:
    profile = container.revise_profile.execute(
        principal,
        profile_id=profile_id,
        name=payload.name,
        options=payload.options.to_options(),
    )
    return ProfileOut.from_domain(profile)


@router.get("/{profile_id}/versions", response_model=PageOut[ProfileVersionOut])
def list_profile_versions(
    profile_id: UUID,
    principal: PrincipalDep,
    container: ContainerDep,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 20,
) -> PageOut[ProfileVersionOut]:
    entries, total = container.list_profile_versions.execute(
        principal,
        profile_id=profile_id,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return PageOut[ProfileVersionOut](
        items=[ProfileVersionOut.from_domain(entry) for entry in entries],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.delete("/{profile_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_profile(profile_id: UUID, principal: PrincipalDep, container: ContainerDep) -> Response:
    container.delete_profile.execute(principal, profile_id=profile_id)
    return Response(status_code=204)
