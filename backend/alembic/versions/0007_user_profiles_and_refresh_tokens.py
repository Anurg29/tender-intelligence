"""Add user profile fields and rotating hashed refresh tokens.

Revision ID: 0007_user_profiles_refresh
Revises: 0006_bid_vault_and_documents
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_user_profiles_refresh"
down_revision: str | Sequence[str] | None = "0006_bid_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone_number", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("job_title", sa.Text(), nullable=True))
    op.create_table(
        "refresh_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_hash"),
    )
    op.create_index(
        "idx_refresh_tokens_user_active",
        "refresh_tokens",
        ["user_id", "revoked_at", "expires_at"],
    )
    op.execute("ALTER TABLE public.refresh_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.refresh_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY refresh_tokens_org_isolation ON public.refresh_tokens
          FOR ALL
          USING (organization_id = public.app_current_organization_id())
          WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS refresh_tokens_org_isolation ON public.refresh_tokens")
    op.execute("ALTER TABLE public.refresh_tokens DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_refresh_tokens_user_active", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_column("users", "job_title")
    op.drop_column("users", "phone_number")
