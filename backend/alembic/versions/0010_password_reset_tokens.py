"""Add password_reset_tokens table for forgot/reset password workflow.

Revision ID: 0010_password_reset_tokens
Revises: 0009_decisions_proofs_versions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_password_reset_tokens"
down_revision: str | Sequence[str] | None = "0009_decisions_proofs_versions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "password_reset_tokens",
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
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_hash"),
    )
    op.create_index(
        "idx_password_reset_tokens_user_active",
        "password_reset_tokens",
        ["user_id", "used_at", "expires_at"],
    )
    op.execute("ALTER TABLE public.password_reset_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.password_reset_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY IF EXISTS password_reset_tokens_org_isolation ON public.password_reset_tokens"
    )
    op.execute(
        """
        CREATE POLICY password_reset_tokens_org_isolation ON public.password_reset_tokens
            FOR ALL
            USING (organization_id = public.app_current_organization_id())
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS password_reset_tokens_org_isolation ON public.password_reset_tokens"
    )
    op.execute("ALTER TABLE public.password_reset_tokens DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_password_reset_tokens_user_active", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
