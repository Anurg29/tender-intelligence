"""Create category_master table, seed default MSME categories, and apply RLS.

Revision ID: 0005_category_master
Revises: 0004_msme_categories
Create Date: 2026-12-14 23:45:00
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from app.modules.eligibility.categorizer import DEFAULT_CATEGORY_SEEDS

revision: str = "0005_category_master"
down_revision: str | Sequence[str] | None = "0004_msme_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "category_master",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "keywords",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("100"), nullable=False),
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
        sa.UniqueConstraint("slug", name="uq_category_master_slug"),
    )
    op.create_index(
        "idx_category_master_active_sort",
        "category_master",
        ["is_active", "sort_order", "slug"],
    )

    conn = op.get_bind()
    insert_stmt = sa.text(
        """
        INSERT INTO public.category_master (
            id, slug, display_name, description, keywords, is_active, sort_order
        )
        VALUES (
            :id, :slug, :display_name, :description, :keywords, true, :sort_order
        )
        ON CONFLICT (slug) DO NOTHING
        """
    )
    for seed in DEFAULT_CATEGORY_SEEDS:
        conn.execute(
            insert_stmt,
            {
                "id": uuid4(),
                "slug": seed.slug,
                "display_name": seed.display_name,
                "description": seed.description,
                "keywords": list(seed.keywords),
                "sort_order": seed.sort_order,
            },
        )

    op.execute("ALTER TABLE public.category_master ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.category_master FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS category_master_select_all ON public.category_master")
    op.execute(
        """
        CREATE POLICY category_master_select_all ON public.category_master
            FOR SELECT
            USING (true)
        """
    )
    op.execute("DROP POLICY IF EXISTS category_master_write_auth ON public.category_master")
    op.execute(
        """
        CREATE POLICY category_master_write_auth ON public.category_master
            FOR ALL
            USING (public.app_current_organization_id() IS NOT NULL)
            WITH CHECK (public.app_current_organization_id() IS NOT NULL)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS category_master_write_auth ON public.category_master")
    op.execute("DROP POLICY IF EXISTS category_master_select_all ON public.category_master")
    op.execute("ALTER TABLE public.category_master DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_category_master_active_sort", table_name="category_master")
    op.drop_table("category_master")
