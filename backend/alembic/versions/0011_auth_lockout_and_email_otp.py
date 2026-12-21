"""Add login lockout columns on users and email_otp_challenges table.

Revision ID: 0011_auth_lockout_and_email_otp
Revises: 0010_password_reset_tokens
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_auth_lockout_and_email_otp"
down_revision: str | Sequence[str] | None = "0010_password_reset_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "failed_login_attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "users",
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "email_otp_challenges",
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
        sa.Column("otp_hash", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False, server_default="login"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_email_otp_challenges_user_active",
        "email_otp_challenges",
        ["user_id", "used_at", "expires_at"],
    )
    op.execute("ALTER TABLE public.email_otp_challenges ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.email_otp_challenges FORCE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY IF EXISTS email_otp_challenges_org_isolation ON public.email_otp_challenges"
    )
    op.execute(
        """
        CREATE POLICY email_otp_challenges_org_isolation ON public.email_otp_challenges
            FOR ALL
            USING (organization_id = public.app_current_organization_id())
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS email_otp_challenges_org_isolation ON public.email_otp_challenges"
    )
    op.execute("ALTER TABLE public.email_otp_challenges DISABLE ROW LEVEL SECURITY")
    op.drop_index("idx_email_otp_challenges_user_active", table_name="email_otp_challenges")
    op.drop_table("email_otp_challenges")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
