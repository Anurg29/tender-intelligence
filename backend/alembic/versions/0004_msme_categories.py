"""Add multi-category and MSME small-business profile/filter columns.

Revision ID: 0004_msme_categories
Revises: 0003_website_links_index
Create Date: 2026-12-14 23:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_msme_categories"
down_revision: str | Sequence[str] | None = "0003_website_links_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column(
            "business_categories",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "preferred_states",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "organizations",
        sa.Column("annual_turnover_inr", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "is_msme_registered",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "organizations",
        sa.Column("max_emd_inr", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    op.add_column(
        "tenders",
        sa.Column("category", sa.Text(), server_default=sa.text("'general'"), nullable=False),
    )
    op.add_column("tenders", sa.Column("location_state", sa.Text(), nullable=True))
    op.add_column("tenders", sa.Column("location_city", sa.Text(), nullable=True))
    op.add_column("tenders", sa.Column("estimated_value_inr", sa.BigInteger(), nullable=True))
    op.add_column("tenders", sa.Column("emd_amount_inr", sa.BigInteger(), nullable=True))
    op.add_column(
        "tenders",
        sa.Column("is_msme_exempt", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index("idx_tenders_category", "tenders", ["organization_id", "category"])
    op.create_index(
        "idx_tenders_msme_emd",
        "tenders",
        ["organization_id", "is_msme_exempt", "emd_amount_inr"],
    )

    # Allow organizations to update their own MSME business profile under RLS
    op.execute("DROP POLICY IF EXISTS organizations_update_own ON public.organizations")
    op.execute(
        """
        CREATE POLICY organizations_update_own ON public.organizations
            FOR UPDATE
            USING (id = public.app_current_organization_id())
            WITH CHECK (id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS organizations_update_own ON public.organizations")
    op.drop_index("idx_tenders_msme_emd", table_name="tenders")
    op.drop_index("idx_tenders_category", table_name="tenders")
    op.drop_column("tenders", "is_msme_exempt")
    op.drop_column("tenders", "emd_amount_inr")
    op.drop_column("tenders", "estimated_value_inr")
    op.drop_column("tenders", "location_city")
    op.drop_column("tenders", "location_state")
    op.drop_column("tenders", "category")

    op.drop_column("organizations", "updated_at")
    op.drop_column("organizations", "max_emd_inr")
    op.drop_column("organizations", "is_msme_registered")
    op.drop_column("organizations", "annual_turnover_inr")
    op.drop_column("organizations", "preferred_states")
    op.drop_column("organizations", "business_categories")
