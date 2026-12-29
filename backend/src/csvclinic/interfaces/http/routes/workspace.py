"""Routes de l'espace : lecture, rétention et membres (écriture réservée à l'administrateur)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from csvclinic.domain.workspace.value_objects import Role
from csvclinic.interfaces.http.dependencies import ContainerDep, PrincipalDep, require_csrf
from csvclinic.interfaces.http.schemas import (
    AddMemberRequest,
    MemberOut,
    PageOut,
    RetentionRequest,
    WorkspaceOut,
)

router = APIRouter(prefix="/workspace", tags=["workspace"])
PageQuery = Annotated[int, Query(ge=1)]
PageSizeQuery = Annotated[int, Query(ge=1, le=100, alias="pageSize")]


@router.get("", response_model=WorkspaceOut)
def get_workspace(principal: PrincipalDep, container: ContainerDep) -> WorkspaceOut:
    workspace, _ = container.get_workspace.execute(principal)
    return WorkspaceOut.from_domain(workspace)


@router.patch("", response_model=WorkspaceOut, dependencies=[Depends(require_csrf)])
def update_workspace(
    payload: RetentionRequest, principal: PrincipalDep, container: ContainerDep
) -> WorkspaceOut:
    workspace = container.update_retention.execute(principal, hours=payload.retention_hours)
    return WorkspaceOut.from_domain(workspace)


@router.get("/members", response_model=PageOut[MemberOut])
def list_members(
    principal: PrincipalDep,
    container: ContainerDep,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 20,
) -> PageOut[MemberOut]:
    members, total = container.list_members.execute(
        principal, offset=(page - 1) * page_size, limit=page_size
    )
    return PageOut[MemberOut](
        items=[MemberOut.from_domain(member) for member in members],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/members",
    status_code=201,
    response_model=MemberOut,
    dependencies=[Depends(require_csrf)],
)
def add_member(
    payload: AddMemberRequest, principal: PrincipalDep, container: ContainerDep
) -> MemberOut:
    member = container.add_member.execute(principal, email=payload.email, role=Role(payload.role))
    return MemberOut.from_domain(member)


@router.delete("/members/{user_id}", status_code=204, dependencies=[Depends(require_csrf)])
def remove_member(user_id: UUID, principal: PrincipalDep, container: ContainerDep) -> Response:
    container.remove_member.execute(principal, user_id=user_id)
    return Response(status_code=204)
