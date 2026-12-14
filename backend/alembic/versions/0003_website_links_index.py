"""Add website_links table and is_current index swap columns.

Revision ID: 0003_website_links_index
Revises: 0002_rls_policies
Create Date: 2026-12-14 23:28:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_website_links_index"
down_revision: str | Sequence[str] | None = "0002_rls_policies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "document_versions",
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "document_chunks",
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.create_index(
        "idx_doc_chunks_org_current",
        "document_chunks",
        ["organization_id", "is_current", "tender_id"],
    )

    op.create_table(
        "website_links",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tender_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=False),
        sa.Column(
            "allowed_domains",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "scraper_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "sync_interval_hours", sa.Integer(), server_default=sa.text("4"), nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "next_fetch_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_content_hash", sa.Text(), nullable=True),
        sa.Column("last_status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portal_id"], ["portals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "website_url", name="uq_website_links_org_url"),
    )
    op.create_index("idx_website_links_due", "website_links", ["is_active", "next_fetch_at"])
    op.create_index("idx_website_links_org", "website_links", ["organization_id"])

    op.execute("ALTER TABLE public.website_links ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.website_links FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS website_links_org_isolation ON public.website_links")
    op.execute(
        """
        CREATE POLICY website_links_org_isolation ON public.website_links
            FOR ALL
            USING (organization_id = public.app_current_organization_id())
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS website_links_org_isolation ON public.website_links")
    op.execute("ALTER TABLE public.website_links DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_website_links_org", table_name="website_links")
    op.drop_index("idx_website_links_due", table_name="website_links")
    op.drop_table("website_links")

    op.drop_index("idx_doc_chunks_org_current", table_name="document_chunks")
    op.drop_column("document_chunks", "is_current")
    op.drop_column("document_versions", "is_current")
