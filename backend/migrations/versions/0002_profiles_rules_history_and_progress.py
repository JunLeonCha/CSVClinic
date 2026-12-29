"""V2 : profils de nettoyage versionnés, trace des règles par job, progression des jobs.

Revision ID: 0002_profiles_rules_history
Revises: 0001_initial_schema
Create Date: 2026-10-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_profiles_rules_history"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cleaning_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("changed_by", sa.Uuid(), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("current_version >= 1", name="current_version_positive"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "name", name="cleaning_profiles_name_unique"),
    )
    op.create_index("ix_cleaning_profiles_workspace_id", "cleaning_profiles", ["workspace_id"])

    op.create_table(
        "cleaning_profile_versions",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("changed_by", sa.Uuid(), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["cleaning_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("profile_id", "version"),
    )

    op.add_column("csv_jobs", sa.Column("profile_id", sa.Uuid(), nullable=True))
    op.add_column("csv_jobs", sa.Column("profile_name", sa.Text(), nullable=True))
    op.add_column("csv_jobs", sa.Column("profile_version", sa.Integer(), nullable=True))
    op.add_column(
        "csv_jobs",
        sa.Column("processed_rows", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
    )
    op.create_foreign_key(
        "csv_jobs_profile_id_fkey",
        "csv_jobs",
        "cleaning_profiles",
        ["profile_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_csv_jobs_profile_id", "csv_jobs", ["profile_id"])
    op.create_check_constraint("processed_rows_non_negative", "csv_jobs", "processed_rows >= 0")
    op.create_check_constraint(
        "profile_version_positive",
        "csv_jobs",
        "profile_version IS NULL OR profile_version >= 1",
    )


def downgrade() -> None:
    op.drop_constraint("profile_version_positive", "csv_jobs", type_="check")
    op.drop_constraint("processed_rows_non_negative", "csv_jobs", type_="check")
    op.drop_index("ix_csv_jobs_profile_id", table_name="csv_jobs")
    op.drop_constraint("csv_jobs_profile_id_fkey", "csv_jobs", type_="foreignkey")
    op.drop_column("csv_jobs", "processed_rows")
    op.drop_column("csv_jobs", "profile_version")
    op.drop_column("csv_jobs", "profile_name")
    op.drop_column("csv_jobs", "profile_id")
    op.drop_table("cleaning_profile_versions")
    op.drop_index("ix_cleaning_profiles_workspace_id", table_name="cleaning_profiles")
    op.drop_table("cleaning_profiles")
