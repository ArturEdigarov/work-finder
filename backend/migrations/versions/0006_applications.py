"""applications

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23 12:44:16.523983
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "applications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("company_enc", sa.Text(), nullable=False),
        sa.Column("title_enc", sa.Text(), nullable=False),
        sa.Column("url_enc", sa.Text(), nullable=True),
        sa.Column("contact_enc", sa.Text(), nullable=True),
        sa.Column("notes_enc", sa.Text(), nullable=True),
        sa.Column("vacancy_text_enc", sa.Text(), nullable=True),
        sa.Column("next_step_enc", sa.Text(), nullable=True),
        sa.Column("next_step_on", sa.Date(), nullable=True),
        sa.Column("followed_up_on", sa.Date(), nullable=True),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("source", sa.String(length=60), nullable=True),
        sa.Column("job_type", sa.String(length=20), nullable=True),
        sa.Column("cv_version", sa.String(length=60), nullable=True),
        sa.Column("applied_on", sa.Date(), nullable=True),
        sa.Column("undo", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("pay_min", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("pay_max", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("pay_period", sa.String(length=8), nullable=False),
        sa.Column("fit_pct", sa.Integer(), nullable=True),
        sa.Column("fit_source", sa.String(length=8), nullable=True),
        sa.Column("fit_status", sa.String(length=16), nullable=True),
        sa.Column("fit_details_enc", sa.Text(), nullable=True),
        sa.Column("connects", sa.Integer(), nullable=True),
        sa.Column("client_rating", sa.Numeric(precision=2, scale=1), nullable=True),
        sa.Column("competitors", sa.Integer(), nullable=True),
        sa.Column("earned", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('job', 'freelance')", name=op.f("ck_applications_kind_valid")),
        sa.CheckConstraint(
            "status IN ('saved', 'applied', 'viewed', 'replied', 'interview', 'offer', 'accepted', 'rejected', 'withdrawn')",
            name=op.f("ck_applications_status_valid"),
        ),
        sa.CheckConstraint("fit_pct BETWEEN 0 AND 100", name=op.f("ck_applications_fit_pct_range")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_applications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
    )
    op.create_index(op.f("ix_applications_user_id"), "applications", ["user_id"], unique=False)
    op.create_table(
        "application_events",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("happened_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_application_events_application_id_applications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_events")),
    )
    op.create_index(
        op.f("ix_application_events_application_id"),
        "application_events",
        ["application_id"],
        unique=False,
    )
    op.add_column(
        "users", sa.Column("weekly_goal", sa.Integer(), server_default="10", nullable=False)
    )
    op.add_column("users", sa.Column("reminded_on", sa.Date(), nullable=True))


def downgrade() -> None:

    op.drop_column("users", "reminded_on")
    op.drop_column("users", "weekly_goal")
    op.drop_index(op.f("ix_application_events_application_id"), table_name="application_events")
    op.drop_table("application_events")
    op.drop_index(op.f("ix_applications_user_id"), table_name="applications")
    op.drop_table("applications")
