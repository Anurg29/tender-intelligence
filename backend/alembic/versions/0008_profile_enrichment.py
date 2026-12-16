"""Enrich user and organization profile masters.

Revision ID: 0008_profile_enrichment
Revises: 0007_user_profiles_refresh
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_profile_enrichment"
down_revision: str | Sequence[str] | None = "0007_user_profiles_refresh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    org_text_cols = (
        "registered_city",
        "registered_state",
        "registered_postal_code",
        "website_url",
        "organization_size",
        "business_description",
    )
    for name in org_text_cols:
        op.add_column("organizations", sa.Column(name, sa.Text(), nullable=True))
    op.add_column(
        "organizations",
        sa.Column("registered_country", sa.Text(), server_default="IN", nullable=False),
    )
    op.add_column(
        "organizations",
        sa.Column("primary_contact_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_org_primary_contact",
        "organizations",
        "users",
        ["primary_contact_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "organizations",
        sa.Column("profile_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("preferred_language", sa.Text(), server_default="en", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "notification_preferences",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column("users", sa.Column("avatar_storage_path", sa.Text(), nullable=True))
    op.add_column(
        "users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "users", sa.Column("last_password_changed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "users",
        sa.Column("mfa_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    user_cols = (
        "mfa_enabled",
        "last_password_changed_at",
        "email_verified_at",
        "avatar_storage_path",
        "notification_preferences",
        "preferred_language",
    )
    for name in user_cols:
        op.drop_column("users", name)
    op.drop_constraint("fk_org_primary_contact", "organizations", type_="foreignkey")
    org_drop_cols = (
        "profile_completed_at",
        "primary_contact_user_id",
        "registered_country",
        "business_description",
        "organization_size",
        "website_url",
        "registered_postal_code",
        "registered_state",
        "registered_city",
    )
    for name in org_drop_cols:
        op.drop_column("organizations", name)
