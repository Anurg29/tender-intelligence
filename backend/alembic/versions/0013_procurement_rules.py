"""Add versioned procurement_rules table with Indian GFR/MSME/MII reference seeds.

Revision ID: 0013_procurement_rules
Revises: 0012_processing_jobs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_procurement_rules"
down_revision: str | Sequence[str] | None = "0012_processing_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_SEED_RULES = (
    (
        "GFR-2017-R170",
        "MSME / Udyam EMD Exemption (MSE Order 2012 & GFR Rule 170)",
        (
            "Under GFR 2017 Rule 170 and Public Procurement Policy for MSEs, Udyam-registered "
            "Micro & Small Enterprises are generally exempt from EMD submission unless excluded."
        ),
        "MSME",
        '["emd", "earnest money", "msme", "mse", "udyam", "bid security", "exempt"]',
        "2017-03-08",
        "https://doe.gov.in/general-financial-rules",
        "GFR-2017",
    ),
    (
        "GFR-2017-R171",
        "Performance Security / PBG Requirement (GFR Rule 171)",
        (
            "Even where MSEs receive EMD waiver at bid stage, successful awardees must still "
            "furnish Performance Security Deposit (typically 3%-5% of contract value) per NIT."
        ),
        "GFR",
        '["performance", "pbg", "security deposit", "bank guarantee"]',
        "2017-03-08",
        "https://doe.gov.in/general-financial-rules",
        "GFR-2017",
    ),
    (
        "PP-MII-ORDER",
        "Public Procurement (Preference to Make in India) Order",
        (
            "Class-I (>=50% local content) and Class-II (>=20%) local suppliers may claim "
            "purchase preference when specified in Central/State procurement notices."
        ),
        "MII",
        '["make in india", "local content", "domestic", "class-i", "class i", "dpiit"]',
        "2020-09-16",
        "https://dpiit.gov.in/public-procurement",
        "MII-2020",
    ),
    (
        "GFR-2017-R173-CORR",
        "Corrigendum & Amendment Precedence",
        (
            "Published corrigenda supersede original NIT clauses. Always verify you are "
            "quoting from the latest active DocumentVersion (is_current = true)."
        ),
        "GFR",
        '["corrigendum", "amendment", "extension", "revised", "updated"]',
        "2017-03-08",
        "https://doe.gov.in/general-financial-rules",
        "GFR-2017",
    ),
    (
        "PROC-AFFIDAVIT-NB",
        "Non-Blacklisting & Debarment Disclosure",
        (
            "Self-declaration of non-debarment and CA-certified annual turnover schedules are "
            "mandatory pre-qualification documents across Government eProcurement portals."
        ),
        "GENERAL",
        '["blacklist", "debar", "affidavit", "undertaking", "turnover", "audit"]',
        "2017-03-08",
        "https://eprocure.gov.in",
        "GENERAL-1.0",
    ),
)


def upgrade() -> None:
    op.create_table(
        "procurement_rules",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("rule_code", sa.Text(), nullable=False, unique=True),
        sa.Column("rule_title", sa.Text(), nullable=False),
        sa.Column("rule_text", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False, server_default="GENERAL"),
        sa.Column(
            "keywords",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_version", sa.Text(), nullable=False, server_default="1.0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
    )
    op.create_index(
        "idx_procurement_rules_active_cat",
        "procurement_rules",
        ["is_active", "category"],
    )

    conn = op.get_bind()
    for code, title, text_body, category, keywords_json, eff_from, src_url, src_ver in _SEED_RULES:
        conn.execute(
            sa.text(
                """
                INSERT INTO public.procurement_rules (
                    rule_code, rule_title, rule_text, category, keywords,
                    effective_from, source_url, source_version, is_active
                )
                VALUES (
                    :rule_code, :rule_title, :rule_text, :category, CAST(:keywords AS jsonb),
                    CAST(:effective_from AS date), :source_url, :source_version, true
                )
                ON CONFLICT (rule_code) DO NOTHING
                """
            ),
            {
                "rule_code": code,
                "rule_title": title,
                "rule_text": text_body,
                "category": category,
                "keywords": keywords_json,
                "effective_from": eff_from,
                "source_url": src_url,
                "source_version": src_ver,
            },
        )


def downgrade() -> None:
    op.drop_index("idx_procurement_rules_active_cat", table_name="procurement_rules")
    op.drop_table("procurement_rules")
