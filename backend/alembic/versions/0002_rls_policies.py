"""Enable PostgreSQL Row Level Security across all organization-owned tables.

Revision ID: 0002_rls_policies
Revises: 0001_linked_core_documents_and_pgvector
Create Date: 2026-12-14 23:06:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_rls_policies"
down_revision: str | Sequence[str] | None = "0001_linked_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORG_TABLES = (
    "users",
    "portals",
    "tenders",
    "crawl_jobs",
    "documents",
    "document_versions",
    "document_chunks",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_current_organization_id()
        RETURNS UUID
        LANGUAGE plpgsql
        STABLE
        AS $$
        DECLARE
            claim_val TEXT;
            jwt_claims JSONB;
        BEGIN
            claim_val := nullif(current_setting('request.jwt.claim.organization_id', true), '');
            IF claim_val IS NOT NULL THEN
                RETURN claim_val::uuid;
            END IF;

            claim_val := nullif(current_setting('request.jwt.claims', true), '');
            IF claim_val IS NOT NULL THEN
                jwt_claims := claim_val::jsonb;
                IF nullif(jwt_claims ->> 'organization_id', '') IS NOT NULL THEN
                    RETURN (jwt_claims ->> 'organization_id')::uuid;
                END IF;
                IF nullif(jwt_claims -> 'app_metadata' ->> 'organization_id', '') IS NOT NULL THEN
                    RETURN (jwt_claims -> 'app_metadata' ->> 'organization_id')::uuid;
                END IF;
            END IF;

            RETURN NULL;
        EXCEPTION
            WHEN invalid_text_representation THEN
                RETURN NULL;
        END;
        $$;
        """
    )

    op.execute("ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS organizations_select_own ON public.organizations")
    op.execute(
        """
        CREATE POLICY organizations_select_own ON public.organizations
            FOR SELECT
            USING (id = public.app_current_organization_id())
        """
    )

    for tbl in _ORG_TABLES:
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_org_isolation ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_org_isolation ON public.{tbl}
                FOR ALL
                USING (organization_id = public.app_current_organization_id())
                WITH CHECK (organization_id = public.app_current_organization_id())
            """
        )

    op.execute("ALTER TABLE public.activity_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.activity_logs FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS activity_logs_select_own ON public.activity_logs")
    op.execute(
        """
        CREATE POLICY activity_logs_select_own ON public.activity_logs
            FOR SELECT
            USING (organization_id = public.app_current_organization_id())
        """
    )
    op.execute("DROP POLICY IF EXISTS activity_logs_insert_own ON public.activity_logs")
    op.execute(
        """
        CREATE POLICY activity_logs_insert_own ON public.activity_logs
            FOR INSERT
            WITH CHECK (organization_id = public.app_current_organization_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS activity_logs_insert_own ON public.activity_logs")
    op.execute("DROP POLICY IF EXISTS activity_logs_select_own ON public.activity_logs")
    op.execute("ALTER TABLE public.activity_logs DISABLE ROW LEVEL SECURITY")

    for tbl in reversed(_ORG_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_org_isolation ON public.{tbl}")
        op.execute(f"ALTER TABLE public.{tbl} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP POLICY IF EXISTS organizations_select_own ON public.organizations")
    op.execute("ALTER TABLE public.organizations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS public.app_current_organization_id()")
