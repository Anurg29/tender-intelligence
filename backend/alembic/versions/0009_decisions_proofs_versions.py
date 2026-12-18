"""Add tender_bid_decisions, company_certificates, saved_tender_searches, and version metadata.

Revision ID: 0009_decisions_proofs_versions
Revises: 0008_profile_enrichment
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_decisions_proofs_versions"
down_revision: str | Sequence[str] | None = "0008_profile_enrichment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "tender_bid_decisions",
    "company_certificates",
    "saved_tender_searches",
)


def upgrade() -> None:
    op.add_column(
        "document_versions",
        sa.Column(
            "document_category",
            sa.Text(),
            server_default=sa.text("'notice'"),
            nullable=False,
        ),
    )
    op.add_column(
        "document_versions",
        sa.Column("scan_confidence_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "document_versions",
        sa.Column(
            "requires_scan_review",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "document_versions",
        sa.Column(
            "extracted_tender_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )

    op.create_table(
        "tender_bid_decisions",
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
            nullable=False,
        ),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("bid_decision", sa.Text(), nullable=False),
        sa.Column("decision_reason", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "portal_deadline_verified",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "recheck_required",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "reviewed_document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.CheckConstraint(
            "bid_decision IN ('bid', 'hold', 'no_bid')",
            name="ck_tender_bid_decisions_value",
        ),
        sa.UniqueConstraint(
            "organization_id", "tender_id", name="uq_tender_bid_decisions_org_tender"
        ),
    )
    op.create_index(
        "idx_tender_bid_decisions_org_recheck",
        "tender_bid_decisions",
        ["organization_id", "recheck_required"],
    )

    op.create_table(
        "company_certificates",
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
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("certificate_type", sa.Text(), nullable=False),
        sa.Column("certificate_title", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column(
            "file_type",
            sa.Text(),
            server_default=sa.text("'application/pdf'"),
            nullable=False,
        ),
        sa.Column("file_checksum", sa.Text(), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column(
            "verification_status",
            sa.Text(),
            server_default=sa.text("'verified'"),
            nullable=False,
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "verification_status IN ('verified', 'pending_review', 'rejected')",
            name="ck_company_certificates_status",
        ),
    )
    op.create_index(
        "idx_company_certificates_org_type",
        "company_certificates",
        ["organization_id", "certificate_type"],
    )

    op.create_table(
        "saved_tender_searches",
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
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("search_name", sa.Text(), nullable=False),
        sa.Column(
            "search_filters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "alerts_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_saved_tender_searches_org",
        "saved_tender_searches",
        ["organization_id"],
    )

    for tbl in _RLS_TABLES:
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_org_isolation ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_org_isolation ON public.{tbl}
                FOR ALL
                USING (organization_id = public.app_current_organization_id())
                WITH CHECK (organization_id = public.app_current_organization_id())
            """
        )


def downgrade() -> None:
    for tbl in reversed(_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_org_isolation ON public.{tbl}")
        op.execute(f"ALTER TABLE public.{tbl} DISABLE ROW LEVEL SECURITY")

    op.drop_index("idx_saved_tender_searches_org", table_name="saved_tender_searches")
    op.drop_table("saved_tender_searches")

    op.drop_index("idx_company_certificates_org_type", table_name="company_certificates")
    op.drop_table("company_certificates")

    op.drop_index("idx_tender_bid_decisions_org_recheck", table_name="tender_bid_decisions")
    op.drop_table("tender_bid_decisions")

    for col in (
        "extracted_tender_summary",
        "requires_scan_review",
        "scan_confidence_score",
        "document_category",
    ):
        op.drop_column("document_versions", col)
