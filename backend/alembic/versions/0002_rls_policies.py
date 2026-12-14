"""Enable PostgreSQL Row Level Security across all tenant-owned tables.

Revision ID: 0002_rls_policies
Revises: 0001_week1_core_and_pgvector
Create Date: 2026-12-14 22:41:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_rls_policies"
down_revision: str | Sequence[str] | None = "0001_week1_core_and_pgvector"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = (
    "tender_sources",
    "tenders",
    "ingestion_jobs",
    "chunks",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_current_tenant_id()
        RETURNS UUID
        LANGUAGE plpgsql
        STABLE
        AS $$
        DECLARE
            claim_val TEXT;
            jwt_claims JSONB;
        BEGIN
            claim_val := nullif(current_setting('request.jwt.claim.tenant_id', true), '');
            IF claim_val IS NOT NULL THEN
                RETURN claim_val::uuid;
            END IF;

            claim_val := nullif(current_setting('request.jwt.claims', true), '');
            IF claim_val IS NOT NULL THEN
                jwt_claims := claim_val::jsonb;
                IF nullif(jwt_claims ->> 'tenant_id', '') IS NOT NULL THEN
                    RETURN (jwt_claims ->> 'tenant_id')::uuid;
                END IF;
                IF nullif(jwt_claims -> 'app_metadata' ->> 'tenant_id', '') IS NOT NULL THEN
                    RETURN (jwt_claims -> 'app_metadata' ->> 'tenant_id')::uuid;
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

    op.execute("ALTER TABLE public.tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenants FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenants_select_own ON public.tenants")
    op.execute(
        """
        CREATE POLICY tenants_select_own ON public.tenants
            FOR SELECT
            USING (id = public.app_current_tenant_id())
        """
    )

    for tbl in _TENANT_TABLES:
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON public.{tbl}
                FOR ALL
                USING (tenant_id = public.app_current_tenant_id())
                WITH CHECK (tenant_id = public.app_current_tenant_id())
            """
        )

    op.execute("ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS audit_logs_select_own ON public.audit_logs")
    op.execute(
        """
        CREATE POLICY audit_logs_select_own ON public.audit_logs
            FOR SELECT
            USING (tenant_id = public.app_current_tenant_id())
        """
    )
    op.execute("DROP POLICY IF EXISTS audit_logs_insert_own ON public.audit_logs")
    op.execute(
        """
        CREATE POLICY audit_logs_insert_own ON public.audit_logs
            FOR INSERT
            WITH CHECK (tenant_id = public.app_current_tenant_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS audit_logs_insert_own ON public.audit_logs")
    op.execute("DROP POLICY IF EXISTS audit_logs_select_own ON public.audit_logs")
    op.execute("ALTER TABLE public.audit_logs DISABLE ROW LEVEL SECURITY")

    for tbl in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON public.{tbl}")
        op.execute(f"ALTER TABLE public.{tbl} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP POLICY IF EXISTS tenants_select_own ON public.tenants")
    op.execute("ALTER TABLE public.tenants DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS public.app_current_tenant_id()")
