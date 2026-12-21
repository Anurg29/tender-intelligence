"""Add durable processing_jobs queue table with lease/heartbeat crash recovery.

Revision ID: 0012_processing_jobs
Revises: 0011_auth_lockout_and_email_otp
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_processing_jobs"
down_revision: str | Sequence[str] | None = "0011_auth_lockout_and_email_otp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "processing_jobs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tender_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenders.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("job_type", sa.Text(), nullable=False, server_default="pdf_index"),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("job_status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("progress_stage", sa.Text(), nullable=False, server_default="uploaded"),
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column(
            "next_run_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("locked_by", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_processing_jobs_org_idem"
        ),
    )
    op.create_index(
        "idx_processing_jobs_claim",
        "processing_jobs",
        ["job_status", "next_run_at"],
    )
    op.create_index(
        "idx_processing_jobs_lease",
        "processing_jobs",
        ["job_status", "lease_expires_at"],
    )
    op.execute("ALTER TABLE public.processing_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.processing_jobs FORCE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY IF EXISTS processing_jobs_org_isolation ON public.processing_jobs"
    )
    op.execute(
        """
        CREATE POLICY processing_jobs_org_isolation ON public.processing_jobs
            FOR ALL
            USING (organization_id = public.app_current_organization_id())
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS processing_jobs_org_isolation ON public.processing_jobs"
    )
    op.execute("ALTER TABLE public.processing_jobs DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_processing_jobs_lease", table_name="processing_jobs")
    op.drop_index("idx_processing_jobs_claim", table_name="processing_jobs")
    op.drop_table("processing_jobs")
