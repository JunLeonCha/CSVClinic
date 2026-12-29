"""Schémas HTTP (Pydantic, JSON en camelCase). Les règles métier restent dans le domaine."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from csvclinic.application.csv_job_use_cases import CsvPreview
from csvclinic.application.identity_use_cases import SessionView
from csvclinic.application.ports import ProfileVersionEntry
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import CleaningProfile
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.workspace.entities import Workspace, WorkspaceMember
from csvclinic.domain.workspace.value_objects import Role


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# --- Requêtes -------------------------------------------------------------------------------


class RegisterRequest(CamelModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(CamelModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RetentionRequest(CamelModel):
    retention_hours: int


class AddMemberRequest(CamelModel):
    email: str = Field(max_length=254)
    role: Literal["ADMIN", "ANALYST"] = "ANALYST"


class OptionsRequest(CamelModel):
    trim_values: bool = True
    normalize_empty_values: bool = True
    remove_exact_duplicates: bool = True
    has_header: bool | None = None

    def to_options(self) -> CleaningOptions:
        return CleaningOptions(
            trim_values=self.trim_values,
            normalize_empty_values=self.normalize_empty_values,
            remove_exact_duplicates=self.remove_exact_duplicates,
            has_header=self.has_header,
        )


class RunJobRequest(OptionsRequest):
    profile_id: UUID | None = None
    profile_version: int | None = Field(default=None, ge=1)


class ProfileWriteRequest(CamelModel):
    name: str = Field(max_length=200)
    options: OptionsRequest = Field(default_factory=OptionsRequest)


# --- Réponses -------------------------------------------------------------------------------


class UserOut(CamelModel):
    id: UUID
    email: str


class WorkspaceOut(CamelModel):
    id: UUID
    name: str
    retention_hours: int

    @classmethod
    def from_domain(cls, workspace: Workspace) -> WorkspaceOut:
        return cls(
            id=workspace.id,
            name=workspace.name,
            retention_hours=workspace.retention.hours,
        )


class SessionOut(CamelModel):
    user: UserOut
    workspace: WorkspaceOut | None
    role: Role | None
    csrf_token: str

    @classmethod
    def from_view(cls, view: SessionView) -> SessionOut:
        return cls(
            user=UserOut(id=view.user.id, email=view.user.email.value),
            workspace=WorkspaceOut.from_domain(view.workspace) if view.workspace else None,
            role=view.membership.role if view.membership else None,
            csrf_token=view.csrf_token,
        )


class MemberOut(CamelModel):
    user_id: UUID
    email: str
    role: Role
    joined_at: datetime

    @classmethod
    def from_domain(cls, member: WorkspaceMember) -> MemberOut:
        return cls(
            user_id=member.user_id,
            email=member.email.value,
            role=member.role,
            joined_at=member.joined_at,
        )


class OptionsOut(CamelModel):
    trim_values: bool
    normalize_empty_values: bool
    remove_exact_duplicates: bool
    has_header: bool | None

    @classmethod
    def from_domain(cls, options: CleaningOptions) -> OptionsOut:
        return cls(
            trim_values=options.trim_values,
            normalize_empty_values=options.normalize_empty_values,
            remove_exact_duplicates=options.remove_exact_duplicates,
            has_header=options.has_header,
        )


class ProfileOut(CamelModel):
    id: UUID
    name: str
    version: int
    options: OptionsOut
    created_at: datetime
    updated_at: datetime
    changed_at: datetime

    @classmethod
    def from_domain(cls, profile: CleaningProfile) -> ProfileOut:
        return cls(
            id=profile.id,
            name=profile.name.value,
            version=profile.version,
            options=OptionsOut.from_domain(profile.current.options),
            created_at=profile.created_at,
            updated_at=profile.updated_at,
            changed_at=profile.current.changed_at,
        )


class ProfileVersionOut(CamelModel):
    version: int
    options: OptionsOut
    changed_by_email: str
    changed_at: datetime

    @classmethod
    def from_domain(cls, entry: ProfileVersionEntry) -> ProfileVersionOut:
        return cls(
            version=entry.version.number,
            options=OptionsOut.from_domain(entry.version.options),
            changed_by_email=entry.changed_by_email,
            changed_at=entry.version.changed_at,
        )


class LimitsOut(CamelModel):
    max_upload_bytes: int
    max_data_rows: int


class ReportOut(CamelModel):
    rows_in: int
    rows_out: int
    duplicates_removed: int
    cells_modified: int
    formula_escaped_cells: int
    error_count: int

    @classmethod
    def from_domain(cls, report: CleaningReport) -> ReportOut:
        return cls(
            rows_in=report.rows_in,
            rows_out=report.rows_out,
            duplicates_removed=report.duplicates_removed,
            cells_modified=report.cells_modified,
            formula_escaped_cells=report.formula_escaped_cells,
            error_count=report.error_count,
        )


class RulesSourceOut(CamelModel):
    profile_id: UUID | None
    profile_name: str
    profile_version: int


class FailureOut(CamelModel):
    code: str
    message: str


class ProfileInfo(CamelModel):
    delimiter: str
    has_header: bool
    column_count: int
    row_count: int | None


class JobOut(CamelModel):
    id: UUID
    status: JobStatus
    original_filename: str
    size_bytes: int
    profile: ProfileInfo
    options: OptionsOut | None
    rules_source: RulesSourceOut | None
    report: ReportOut | None
    failure: FailureOut | None
    attempts: int
    processed_rows: int
    downloadable: bool
    created_at: datetime
    updated_at: datetime
    expires_at: datetime

    @classmethod
    def from_domain(cls, job: CsvJob) -> JobOut:
        source = job.rules_source
        return cls(
            id=job.id,
            status=job.status,
            original_filename=job.original_filename,
            size_bytes=job.input_size_bytes,
            profile=ProfileInfo(
                delimiter=job.profile.delimiter,
                has_header=job.profile.has_header,
                column_count=job.profile.column_count,
                row_count=job.profile.row_count,
            ),
            options=OptionsOut.from_domain(job.options) if job.options is not None else None,
            rules_source=(
                RulesSourceOut(
                    profile_id=source.profile_id,
                    profile_name=source.profile_name,
                    profile_version=source.profile_version,
                )
                if source is not None
                else None
            ),
            report=ReportOut.from_domain(job.report) if job.report is not None else None,
            failure=(
                FailureOut(code=job.failure.code, message=job.failure.message)
                if job.failure is not None
                else None
            ),
            attempts=job.attempts,
            processed_rows=job.processed_rows,
            downloadable=job.status is JobStatus.COMPLETED,
            created_at=job.created_at,
            updated_at=job.updated_at,
            expires_at=job.expires_at,
        )


class PreviewOut(CamelModel):
    columns: list[str]
    rows: list[list[str]]
    delimiter: str
    has_header: bool
    preview_limit: int
    total_rows: int | None

    @classmethod
    def from_domain(cls, preview: CsvPreview, *, preview_limit: int) -> PreviewOut:
        return cls(
            columns=list(preview.columns),
            rows=[list(row) for row in preview.rows],
            delimiter=preview.delimiter,
            has_header=preview.has_header,
            preview_limit=preview_limit,
            total_rows=preview.row_count,
        )


class PageOut[ItemT](CamelModel):
    items: list[ItemT]
    page: int
    page_size: int
    total: int


class HealthOut(CamelModel):
    status: str
    checks: dict[str, str] = Field(default_factory=dict)
