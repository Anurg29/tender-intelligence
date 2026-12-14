"""Add organization company vault fields and bid_packets table with RLS.

Revision ID: 0006_bid_vault
Revises: 0005_category_master
Create Date: 2026-12-14 23:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_bid_vault"
down_revision: str | Sequence[str] | None = "0005_category_master"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("organization_tier", sa.Text(), server_default=sa.text("'msme'"), nullable=False),
    )
    op.add_column("organizations", sa.Column("gst_number", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("pan_number", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("udyam_number", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("registered_address", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("signatory_name", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("signatory_designation", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("contact_email", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("contact_phone", sa.Text(), nullable=True))
    op.add_column(
        "organizations",
        sa.Column(
            "certifications",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "past_projects",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    op.create_table(
        "bid_packets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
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
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "organization_tier",
            sa.Text(),
            server_default=sa.text("'msme'"),
            nullable=False,
        ),
        sa.Column(
            "required_documents",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "generated_sections",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("completeness_score", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'draft'"), nullable=False),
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
        sa.UniqueConstraint("organization_id", "tender_id", name="uq_bid_packets_org_tender"),
    )
    op.create_index("idx_bid_packets_org_tender", "bid_packets", ["organization_id", "tender_id"])

    op.execute("ALTER TABLE public.bid_packets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.bid_packets FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS bid_packets_org_isolation ON public.bid_packets")
    op.execute(
        """
        CREATE POLICY bid_packets_org_isolation ON public.bid_packets
            FOR ALL
            USING (organization_id = public.app_current_organization_id())
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS bid_packets_org_isolation ON public.bid_packets")
    op.execute("ALTER TABLE public.bid_packets DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_bid_packets_org_tender", table_name="bid_packets")
    op.drop_table("bid_packets")

    for col in (
        "past_projects",
        "certifications",
        "contact_phone",
        "contact_email",
        "signatory_designation",
        "signatory_name",
        "registered_address",
        "udyam_number",
        "pan_number",
        "gst_number",
        "organization_tier",
    ):
        op.drop_column("organizations", col)
