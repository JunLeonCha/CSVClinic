"""Routes des jobs CSV : import en flux, historique, aperçu, lancement, export et purge."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from fastapi.responses import StreamingResponse

from csvclinic.application.csv_job_use_cases import PREVIEW_ROWS
from csvclinic.domain.cleaning.job import JobStatus
from csvclinic.interfaces.http.dependencies import ContainerDep, PrincipalDep, require_csrf
from csvclinic.interfaces.http.schemas import JobOut, PageOut, PreviewOut, RunJobRequest

router = APIRouter(prefix="/csv/jobs", tags=["csv-jobs"])


@router.post("", status_code=201, response_model=JobOut, dependencies=[Depends(require_csrf)])
def upload_job(
    principal: PrincipalDep,
    container: ContainerDep,
    file: Annotated[UploadFile, File()],
) -> JobOut:
    # Le fichier est lu et stocké par blocs : la mémoire ne dépend pas de sa taille.
    job = container.upload_csv.execute(
        principal, original_filename=file.filename or "", source=file.file
    )
    return JobOut.from_domain(job)


@router.get("", response_model=PageOut[JobOut])
def list_jobs(
    principal: PrincipalDep,
    container: ContainerDep,
    status: JobStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, alias="pageSize")] = 20,
) -> PageOut[JobOut]:
    jobs, total = container.list_csv_jobs.execute(
        principal, status=status, offset=(page - 1) * page_size, limit=page_size
    )
    return PageOut[JobOut](
        items=[JobOut.from_domain(job) for job in jobs],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: UUID, principal: PrincipalDep, container: ContainerDep) -> JobOut:
    return JobOut.from_domain(container.get_csv_job.execute(principal, job_id=job_id))


@router.get("/{job_id}/preview", response_model=PreviewOut)
def preview_job(job_id: UUID, principal: PrincipalDep, container: ContainerDep) -> PreviewOut:
    preview = container.preview_csv_job.execute(principal, job_id=job_id)
    return PreviewOut.from_domain(preview, preview_limit=PREVIEW_ROWS)


@router.post(
    "/{job_id}/run",
    status_code=202,
    response_model=JobOut,
    dependencies=[Depends(require_csrf)],
)
def run_job(
    job_id: UUID,
    payload: RunJobRequest,
    principal: PrincipalDep,
    container: ContainerDep,
) -> JobOut:
    job = container.run_csv_job.execute(
        principal,
        job_id=job_id,
        options=payload.to_options(),
        profile_id=payload.profile_id,
        profile_version=payload.profile_version,
    )
    return JobOut.from_domain(job)


@router.get("/{job_id}/download")
def download_job(
    job_id: UUID, principal: PrincipalDep, container: ContainerDep
) -> StreamingResponse:
    exported = container.download_csv_job.execute(principal, job_id=job_id)
    return StreamingResponse(
        exported.chunks,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{exported.filename}"',
            "Content-Length": str(exported.size),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/{job_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_job(job_id: UUID, principal: PrincipalDep, container: ContainerDep) -> Response:
    container.delete_csv_job.execute(principal, job_id=job_id)
    return Response(status_code=204)
