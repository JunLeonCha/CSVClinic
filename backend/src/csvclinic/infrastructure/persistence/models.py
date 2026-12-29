"""Modèles ORM PostgreSQL. Détail d'infrastructure : le domaine ne les voit jamais."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Les relations ci-dessous ne servent pas à la lecture : elles disent à l'unit of work de
# SQLAlchemy l'ordre des insertions (parent avant enfant) pour respecter les clés étrangères.
_TIMESTAMP = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())


class WorkspaceRow(Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint("retention_hours BETWEEN 1 AND 24", name="retention_hours_range"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    retention_hours: Mapped[int] = mapped_column(Integer, server_default=text("24"))
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())


class WorkspaceMemberRow(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (CheckConstraint("role IN ('ADMIN', 'ANALYST')", name="role_values"),)

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    # Un compte n'appartient qu'à un seul espace (MVP).
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, unique=True
    )
    role: Mapped[str] = mapped_column(Text)
    joined_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())

    workspace: Mapped[WorkspaceRow] = relationship()
    user: Mapped[UserRow] = relationship()


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    csrf_token: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(_TIMESTAMP, index=True)

    user: Mapped[UserRow] = relationship()


class CleaningProfileRow(Base):
    __tablename__ = "cleaning_profiles"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="cleaning_profiles_name_unique"),
        CheckConstraint("current_version >= 1", name="current_version_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())
    # Version courante : ses règles et son auteur. L'historique complet est dans les versions.
    current_version: Mapped[int] = mapped_column(Integer)
    options: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changed_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())

    creator: Mapped[UserRow] = relationship(foreign_keys=[created_by])


class CleaningProfileVersionRow(Base):
    __tablename__ = "cleaning_profile_versions"

    profile_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("cleaning_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    options: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changed_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())

    profile: Mapped[CleaningProfileRow] = relationship()
    author: Mapped[UserRow] = relationship(foreign_keys=[changed_by])


class CsvJobRow(Base):
    __tablename__ = "csv_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="status_values",
        ),
        CheckConstraint("input_size_bytes >= 0", name="input_size_non_negative"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        CheckConstraint("processed_rows >= 0", name="processed_rows_non_negative"),
        CheckConstraint("char_length(input_sha256) = 64", name="input_sha256_length"),
        CheckConstraint(
            "profile_version IS NULL OR profile_version >= 1", name="profile_version_positive"
        ),
        CheckConstraint(
            "status <> 'COMPLETED' OR (output_path IS NOT NULL AND report IS NOT NULL)",
            name="completed_has_output",
        ),
        CheckConstraint("status <> 'FAILED' OR error_code IS NOT NULL", name="failed_has_error"),
        Index(
            "csv_jobs_claim",
            "created_at",
            postgresql_where=text("status = 'QUEUED'"),
        ),
        Index(
            "csv_jobs_processing_lease",
            "locked_at",
            postgresql_where=text("status = 'PROCESSING'"),
        ),
        Index("csv_jobs_workspace", "workspace_id", "created_at"),
        Index("csv_jobs_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    original_filename: Mapped[str] = mapped_column(Text)
    input_path: Mapped[str] = mapped_column(Text)
    output_path: Mapped[str | None] = mapped_column(Text)
    input_size_bytes: Mapped[int] = mapped_column(BigInteger)
    input_sha256: Mapped[str] = mapped_column(Text)
    input_profile: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(Text)
    options: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Trace des règles : le profil et sa version au moment du lancement. SET NULL à la suppression
    # du profil, mais le nom et la version restent : l'historique reste lisible.
    profile_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("cleaning_profiles.id", ondelete="SET NULL"), index=True
    )
    profile_name: Mapped[str | None] = mapped_column(Text)
    profile_version: Mapped[int | None] = mapped_column(Integer)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    processed_rows: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    locked_at: Mapped[datetime | None] = mapped_column(_TIMESTAMP)
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(_TIMESTAMP, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(_TIMESTAMP)

    workspace: Mapped[WorkspaceRow] = relationship()
    creator: Mapped[UserRow] = relationship(foreign_keys=[created_by])
