"""Repositories SQLAlchemy : traduisent entre modèles ORM et entités du domaine."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from csvclinic.application.ports import ProfileVersionEntry
from csvclinic.domain.cleaning.csv_format import InputProfile
from csvclinic.domain.cleaning.job import CsvJob, JobFailure, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.profile import (
    CleaningProfile,
    ProfileName,
    ProfileVersion,
    RulesSource,
)
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.identity.entities import AuthSession, User
from csvclinic.domain.identity.value_objects import Email
from csvclinic.domain.workspace.entities import Membership, Workspace, WorkspaceMember
from csvclinic.domain.workspace.value_objects import RetentionPolicy, Role
from csvclinic.infrastructure.persistence.models import (
    CleaningProfileRow,
    CleaningProfileVersionRow,
    CsvJobRow,
    SessionRow,
    UserRow,
    WorkspaceMemberRow,
    WorkspaceRow,
)


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(
            UserRow(
                id=user.id,
                email=user.email.value,
                password_hash=user.password_hash,
                created_at=user.created_at,
            )
        )

    def get(self, user_id: UUID) -> User | None:
        row = self._session.get(UserRow, user_id)
        return _user(row) if row is not None else None

    def get_by_email(self, email: Email) -> User | None:
        row = self._session.scalar(select(UserRow).where(UserRow.email == email.value))
        return _user(row) if row is not None else None


class SqlSessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, auth_session: AuthSession) -> None:
        self._session.add(
            SessionRow(
                id=auth_session.id,
                user_id=auth_session.user_id,
                csrf_token=auth_session.csrf_token,
                expires_at=auth_session.expires_at,
            )
        )

    def get(self, session_id: str) -> AuthSession | None:
        row = self._session.get(SessionRow, session_id)
        if row is None:
            return None
        return AuthSession(
            id=row.id,
            user_id=row.user_id,
            csrf_token=row.csrf_token,
            expires_at=row.expires_at,
        )

    def delete(self, session_id: str) -> None:
        row = self._session.get(SessionRow, session_id)
        if row is not None:
            self._session.delete(row)


class SqlWorkspaceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, workspace: Workspace) -> None:
        self._session.add(
            WorkspaceRow(
                id=workspace.id,
                name=workspace.name,
                retention_hours=workspace.retention.hours,
                created_at=workspace.created_at,
            )
        )

    def get(self, workspace_id: UUID) -> Workspace | None:
        row = self._session.get(WorkspaceRow, workspace_id)
        return _workspace(row) if row is not None else None

    def save(self, workspace: Workspace) -> None:
        row = self._session.get(WorkspaceRow, workspace.id)
        if row is None:
            raise LookupError(f"Espace inconnu : {workspace.id}")
        row.name = workspace.name
        row.retention_hours = workspace.retention.hours

    def get_membership(self, user_id: UUID) -> Membership | None:
        row = self._session.scalar(
            select(WorkspaceMemberRow).where(WorkspaceMemberRow.user_id == user_id)
        )
        return _membership(row) if row is not None else None

    def add_membership(self, membership: Membership, *, joined_at: datetime) -> None:
        self._session.add(
            WorkspaceMemberRow(
                workspace_id=membership.workspace_id,
                user_id=membership.user_id,
                role=membership.role.value,
                joined_at=joined_at,
            )
        )

    def remove_membership(self, workspace_id: UUID, user_id: UUID) -> None:
        row = self._session.get(WorkspaceMemberRow, (workspace_id, user_id))
        if row is not None:
            self._session.delete(row)

    def count_admins(self, workspace_id: UUID) -> int:
        count = self._session.scalar(
            select(func.count())
            .select_from(WorkspaceMemberRow)
            .where(
                WorkspaceMemberRow.workspace_id == workspace_id,
                WorkspaceMemberRow.role == Role.ADMIN.value,
            )
        )
        return int(count or 0)

    def list_members(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[WorkspaceMember], int]:
        base = (
            select(WorkspaceMemberRow, UserRow)
            .join(UserRow, UserRow.id == WorkspaceMemberRow.user_id)
            .where(WorkspaceMemberRow.workspace_id == workspace_id)
        )
        total = self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = self._session.execute(
            base.order_by(WorkspaceMemberRow.joined_at, UserRow.email).offset(offset).limit(limit)
        ).all()
        members = [
            WorkspaceMember(
                user_id=member.user_id,
                email=Email(user.email),
                role=Role(member.role),
                joined_at=member.joined_at,
            )
            for member, user in rows
        ]
        return members, int(total or 0)


class SqlCsvJobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, job: CsvJob) -> None:
        self._session.add(
            CsvJobRow(
                id=job.id,
                workspace_id=job.workspace_id,
                created_by=job.created_by,
                original_filename=job.original_filename,
                input_path=job.input_key,
                input_size_bytes=job.input_size_bytes,
                input_sha256=job.input_sha256,
                input_profile=_profile_to_json(job.profile),
                status=job.status.value,
                attempts=job.attempts,
                processed_rows=job.processed_rows,
                options=_options_to_json(job.options) if job.options is not None else None,
                profile_id=job.rules_source.profile_id if job.rules_source is not None else None,
                profile_name=job.rules_source.profile_name
                if job.rules_source is not None
                else None,
                profile_version=(
                    job.rules_source.profile_version if job.rules_source is not None else None
                ),
                created_at=job.created_at,
                updated_at=job.updated_at,
                expires_at=job.expires_at,
            )
        )

    def save(self, job: CsvJob) -> None:
        row = self._session.get(CsvJobRow, job.id)
        if row is None:
            raise LookupError(f"Job inconnu : {job.id}")
        row.status = job.status.value
        row.options = _options_to_json(job.options) if job.options is not None else None
        row.profile_id = job.rules_source.profile_id if job.rules_source is not None else None
        row.profile_name = job.rules_source.profile_name if job.rules_source is not None else None
        row.profile_version = (
            job.rules_source.profile_version if job.rules_source is not None else None
        )
        row.output_path = job.output_key
        row.report = _report_to_json(job.report) if job.report is not None else None
        row.error_code = job.failure.code if job.failure is not None else None
        row.error_message = job.failure.message if job.failure is not None else None
        row.attempts = job.attempts
        row.processed_rows = job.processed_rows
        row.locked_at = job.locked_at
        row.updated_at = job.updated_at

    def find_visible(self, job_id: UUID, workspace_id: UUID, now: datetime) -> CsvJob | None:
        row = self._session.scalar(_visible_statement(job_id, workspace_id, now))
        return _job(row) if row is not None else None

    def find_visible_for_update(
        self, job_id: UUID, workspace_id: UUID, now: datetime
    ) -> CsvJob | None:
        statement = _visible_statement(job_id, workspace_id, now).with_for_update()
        row = self._session.scalar(statement)
        return _job(row) if row is not None else None

    def get_for_update(self, job_id: UUID) -> CsvJob | None:
        row = self._session.scalar(
            select(CsvJobRow).where(CsvJobRow.id == job_id).with_for_update()
        )
        return _job(row) if row is not None else None

    def list_visible(
        self,
        workspace_id: UUID,
        now: datetime,
        *,
        status: JobStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[list[CsvJob], int]:
        base = select(CsvJobRow).where(
            CsvJobRow.workspace_id == workspace_id, CsvJobRow.expires_at > now
        )
        if status is not None:
            base = base.where(CsvJobRow.status == status.value)
        total = self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = self._session.scalars(
            base.order_by(CsvJobRow.created_at.desc()).offset(offset).limit(limit)
        ).all()
        return [_job(row) for row in rows], int(total or 0)

    def claim_next(self, now: datetime, *, lease: timedelta) -> CsvJob | None:
        statement = (
            select(CsvJobRow)
            .where(
                CsvJobRow.expires_at > now,
                or_(
                    CsvJobRow.status == JobStatus.QUEUED.value,
                    and_(
                        CsvJobRow.status == JobStatus.PROCESSING.value,
                        CsvJobRow.locked_at <= now - lease,
                    ),
                ),
            )
            .order_by(CsvJobRow.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = self._session.scalar(statement)
        return _job(row) if row is not None else None

    def list_purgeable(self, now: datetime, *, lease: timedelta, limit: int) -> list[CsvJob]:
        statement = (
            select(CsvJobRow)
            .where(
                CsvJobRow.expires_at <= now,
                or_(
                    CsvJobRow.status != JobStatus.PROCESSING.value,
                    CsvJobRow.locked_at.is_(None),
                    CsvJobRow.locked_at <= now - lease,
                ),
            )
            .order_by(CsvJobRow.expires_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [_job(row) for row in self._session.scalars(statement).all()]

    def delete(self, job_id: UUID) -> None:
        row = self._session.get(CsvJobRow, job_id)
        if row is not None:
            self._session.delete(row)


class SqlCleaningProfileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, profile: CleaningProfile) -> None:
        row = _new_profile_row(profile)
        self._session.add(row)
        self._session.add(_version_row(profile.id, profile.current))

    def get(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None:
        row = self._session.scalar(_profile_statement(profile_id, workspace_id))
        return _profile(row) if row is not None else None

    def get_for_update(self, profile_id: UUID, workspace_id: UUID) -> CleaningProfile | None:
        statement = _profile_statement(profile_id, workspace_id).with_for_update()
        row = self._session.scalar(statement)
        return _profile(row) if row is not None else None

    def find_by_name(self, workspace_id: UUID, name: str) -> CleaningProfile | None:
        row = self._session.scalar(
            select(CleaningProfileRow).where(
                CleaningProfileRow.workspace_id == workspace_id,
                CleaningProfileRow.name == name,
            )
        )
        return _profile(row) if row is not None else None

    def save(self, profile: CleaningProfile, *, new_version: bool) -> None:
        row = self._session.get(CleaningProfileRow, profile.id)
        if row is None:
            raise LookupError(f"Profil inconnu : {profile.id}")
        row.name = profile.name.value
        row.updated_at = profile.updated_at
        row.current_version = profile.current.number
        row.options = _options_to_json(profile.current.options)
        row.changed_by = profile.current.changed_by
        row.changed_at = profile.current.changed_at
        if new_version:
            self._session.add(_version_row(profile.id, profile.current))

    def get_version(self, profile_id: UUID, number: int) -> ProfileVersion | None:
        row = self._session.get(CleaningProfileVersionRow, (profile_id, number))
        return _version(row) if row is not None else None

    def list_profiles(
        self, workspace_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[CleaningProfile], int]:
        base = select(CleaningProfileRow).where(CleaningProfileRow.workspace_id == workspace_id)
        total = self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = self._session.scalars(
            base.order_by(CleaningProfileRow.name).offset(offset).limit(limit)
        ).all()
        return [_profile(row) for row in rows], int(total or 0)

    def list_versions(
        self, profile_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[ProfileVersionEntry], int]:
        base = (
            select(CleaningProfileVersionRow, UserRow)
            .join(UserRow, UserRow.id == CleaningProfileVersionRow.changed_by)
            .where(CleaningProfileVersionRow.profile_id == profile_id)
        )
        total = self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = self._session.execute(
            base.order_by(CleaningProfileVersionRow.version.desc()).offset(offset).limit(limit)
        ).all()
        entries = [
            ProfileVersionEntry(version=_version(version_row), changed_by_email=user.email)
            for version_row, user in rows
        ]
        return entries, int(total or 0)

    def delete(self, profile_id: UUID) -> None:
        row = self._session.get(CleaningProfileRow, profile_id)
        if row is not None:
            self._session.delete(row)


def _profile_statement(profile_id: UUID, workspace_id: UUID) -> Select[CleaningProfileRow]:
    return select(CleaningProfileRow).where(
        CleaningProfileRow.id == profile_id,
        CleaningProfileRow.workspace_id == workspace_id,
    )


def _visible_statement(job_id: UUID, workspace_id: UUID, now: datetime) -> Select[CsvJobRow]:
    return select(CsvJobRow).where(
        CsvJobRow.id == job_id,
        CsvJobRow.workspace_id == workspace_id,
        CsvJobRow.expires_at > now,
    )


def _user(row: UserRow) -> User:
    return User(
        id=row.id,
        email=Email(row.email),
        password_hash=row.password_hash,
        created_at=row.created_at,
    )


def _workspace(row: WorkspaceRow) -> Workspace:
    return Workspace(
        id=row.id,
        name=row.name,
        retention=RetentionPolicy(row.retention_hours),
        created_at=row.created_at,
    )


def _membership(row: WorkspaceMemberRow) -> Membership:
    return Membership(workspace_id=row.workspace_id, user_id=row.user_id, role=Role(row.role))


def _job(row: CsvJobRow) -> CsvJob:
    profile = row.input_profile
    failure = (
        JobFailure(row.error_code, row.error_message or "") if row.error_code is not None else None
    )
    rules_source: RulesSource | None = None
    if row.profile_name is not None and row.profile_version is not None:
        rules_source = RulesSource(
            profile_id=row.profile_id,
            profile_name=row.profile_name,
            profile_version=row.profile_version,
        )
    return CsvJob(
        id=row.id,
        workspace_id=row.workspace_id,
        created_by=row.created_by,
        original_filename=row.original_filename,
        input_key=row.input_path,
        input_size_bytes=row.input_size_bytes,
        input_sha256=row.input_sha256,
        profile=InputProfile(
            delimiter=str(profile["delimiter"]),
            has_header=bool(profile["hasHeader"]),
            column_count=int(profile["columnCount"]),
            row_count=None if profile["rowCount"] is None else int(profile["rowCount"]),
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
        status=JobStatus(row.status),
        options=_options_from_json(row.options) if row.options is not None else None,
        rules_source=rules_source,
        output_key=row.output_path,
        report=_report_from_json(row.report) if row.report is not None else None,
        failure=failure,
        attempts=row.attempts,
        locked_at=row.locked_at,
        processed_rows=row.processed_rows,
    )


def _new_profile_row(profile: CleaningProfile) -> CleaningProfileRow:
    return CleaningProfileRow(
        id=profile.id,
        workspace_id=profile.workspace_id,
        name=profile.name.value,
        created_by=profile.created_by,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
        current_version=profile.current.number,
        options=_options_to_json(profile.current.options),
        changed_by=profile.current.changed_by,
        changed_at=profile.current.changed_at,
    )


def _version_row(profile_id: UUID, version: ProfileVersion) -> CleaningProfileVersionRow:
    return CleaningProfileVersionRow(
        profile_id=profile_id,
        version=version.number,
        options=_options_to_json(version.options),
        changed_by=version.changed_by,
        changed_at=version.changed_at,
    )


def _profile(row: CleaningProfileRow) -> CleaningProfile:
    return CleaningProfile(
        id=row.id,
        workspace_id=row.workspace_id,
        name=ProfileName(row.name),
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        current=ProfileVersion(
            number=row.current_version,
            options=_options_from_json(row.options),
            changed_by=row.changed_by,
            changed_at=row.changed_at,
        ),
    )


def _version(row: CleaningProfileVersionRow) -> ProfileVersion:
    return ProfileVersion(
        number=row.version,
        options=_options_from_json(row.options),
        changed_by=row.changed_by,
        changed_at=row.changed_at,
    )


def _profile_to_json(profile: InputProfile) -> dict[str, Any]:
    return {
        "delimiter": profile.delimiter,
        "hasHeader": profile.has_header,
        "columnCount": profile.column_count,
        "rowCount": profile.row_count,
    }


def _options_to_json(options: CleaningOptions) -> dict[str, Any]:
    return {
        "trimValues": options.trim_values,
        "normalizeEmptyValues": options.normalize_empty_values,
        "removeExactDuplicates": options.remove_exact_duplicates,
        "hasHeader": options.has_header,
    }


def _options_from_json(data: dict[str, Any]) -> CleaningOptions:
    return CleaningOptions(
        trim_values=bool(data["trimValues"]),
        normalize_empty_values=bool(data["normalizeEmptyValues"]),
        remove_exact_duplicates=bool(data["removeExactDuplicates"]),
        has_header=None if data["hasHeader"] is None else bool(data["hasHeader"]),
    )


def _report_to_json(report: CleaningReport) -> dict[str, Any]:
    return {
        "rowsIn": report.rows_in,
        "rowsOut": report.rows_out,
        "duplicatesRemoved": report.duplicates_removed,
        "cellsModified": report.cells_modified,
        "formulaEscapedCells": report.formula_escaped_cells,
        "errorCount": report.error_count,
    }


def _report_from_json(data: dict[str, Any]) -> CleaningReport:
    return CleaningReport(
        rows_in=int(data["rowsIn"]),
        rows_out=int(data["rowsOut"]),
        duplicates_removed=int(data["duplicatesRemoved"]),
        cells_modified=int(data["cellsModified"]),
        formula_escaped_cells=int(data["formulaEscapedCells"]),
        error_count=int(data["errorCount"]),
    )
