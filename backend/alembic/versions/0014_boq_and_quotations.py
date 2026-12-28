"""Add BOQ & Quotation management tables with PostgreSQL Row Level Security.

Revision ID: 0014_boq_and_quotations
Revises: 0013_procurement_rules
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014_boq_and_quotations"
down_revision: str | Sequence[str] | None = "0013_procurement_rules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "boq_documents",
    "boq_items",
    "boq_item_revisions",
    "quotations",
    "quotation_items",
    "quotation_adjustments",
    "quotation_versions",
    "quotation_approvals",
)


def upgrade() -> None:
    op.create_table(
        "boq_documents",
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
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("file_type", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("sheet_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "extraction_status",
            sa.Text(),
            nullable=False,
            server_default="needs_review",
        ),
        sa.Column(
            "validation_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_immutable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("file_type IN ('xlsx', 'xls', 'pdf')", name="ck_boq_documents_file_type"),
        sa.CheckConstraint(
            "extraction_status IN ('parsed', 'needs_review', 'failed')",
            name="ck_boq_documents_status",
        ),
    )
    op.create_index("ix_boq_documents_org_tender", "boq_documents", ["organization_id", "tender_id"])

    op.create_table(
        "boq_items",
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
            "boq_document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("boq_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("line_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("section_name", sa.Text(), nullable=True),
        sa.Column("item_number", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=True),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("estimated_rate", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("source_sheet", sa.Text(), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column(
            "validation_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "raw_row",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "extraction_confidence >= 0 AND extraction_confidence <= 1",
            name="ck_boq_items_confidence",
        ),
    )
    op.create_index(
        "ix_boq_items_org_tender_doc",
        "boq_items",
        ["organization_id", "tender_id", "boq_document_id"],
    )

    op.create_table(
        "boq_item_revisions",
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
            "boq_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("boq_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "revised_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("section_name", sa.Text(), nullable=True),
        sa.Column("item_number", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=True),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("estimated_rate", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("boq_item_id", "revision_number", name="uq_boq_item_revision_num"),
    )
    op.create_index(
        "ix_boq_item_revisions_org_item",
        "boq_item_revisions",
        ["organization_id", "boq_item_id"],
    )

    op.create_table(
        "quotations",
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
            "boq_document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("boq_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False, server_default="INR"),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "is_tax_inclusive",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "separate_cover_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("rounding_mode", sa.Text(), nullable=False, server_default="none"),
        sa.Column("subtotal_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("discount_total", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column(
            "additional_charges_total",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("taxable_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("tax_total", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("rounding_adjustment", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("grand_total", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'rejected', 'submitted')",
            name="ck_quotations_status",
        ),
        sa.CheckConstraint(
            "rounding_mode IN ('none', 'nearest_1', 'nearest_10', 'nearest_100')",
            name="ck_quotations_rounding_mode",
        ),
    )
    op.create_index("ix_quotations_org_tender", "quotations", ["organization_id", "tender_id"])

    op.create_table(
        "quotation_items",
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
            "quotation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quotations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "boq_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("boq_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("material_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("labour_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("equipment_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("other_direct_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("overhead_percent", sa.Numeric(8, 4), nullable=False, server_default="0.0000"),
        sa.Column(
            "profit_margin_percent",
            sa.Numeric(8, 4),
            nullable=False,
            server_default="0.0000",
        ),
        sa.Column("quoted_rate", sa.Numeric(18, 4), nullable=True),
        sa.Column("tax_rate_percent", sa.Numeric(8, 4), nullable=True),
        sa.Column("item_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("tax_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("quotation_id", "boq_item_id", name="uq_quotation_boq_item"),
    )
    op.create_index(
        "ix_quotation_items_org_quotation",
        "quotation_items",
        ["organization_id", "quotation_id"],
    )

    op.create_table(
        "quotation_adjustments",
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
            "quotation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quotations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("adjustment_type", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("calc_mode", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(18, 4), nullable=False),
        sa.Column("computed_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "adjustment_type IN ('discount', 'tax', 'charge')",
            name="ck_quotation_adjustments_type",
        ),
        sa.CheckConstraint("calc_mode IN ('percent', 'fixed')", name="ck_quotation_adjustments_mode"),
    )
    op.create_index(
        "ix_quotation_adjustments_org_quotation",
        "quotation_adjustments",
        ["organization_id", "quotation_id"],
    )

    op.create_table(
        "quotation_versions",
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
            "quotation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quotations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("grand_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("quotation_id", "version_number", name="uq_quotation_version_num"),
    )
    op.create_index(
        "ix_quotation_versions_org_quotation",
        "quotation_versions",
        ["organization_id", "quotation_id"],
    )

    op.create_table(
        "quotation_approvals",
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
            "quotation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quotations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "decision IN ('submitted', 'approved', 'rejected')",
            name="ck_quotation_approvals_decision",
        ),
    )
    op.create_index(
        "ix_quotation_approvals_org_quotation",
        "quotation_approvals",
        ["organization_id", "quotation_id"],
    )

    for tbl in _RLS_TABLES:
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {tbl}_org_isolation ON public.{tbl}
                USING (organization_id = public.app_current_organization_id())
                WITH CHECK (organization_id = public.app_current_organization_id());
            """
        )


def downgrade() -> None:
    for tbl in reversed(_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_org_isolation ON public.{tbl};")
        op.drop_table(tbl)
