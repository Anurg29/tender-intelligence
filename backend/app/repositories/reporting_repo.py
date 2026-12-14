from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.tender import PortalSummaryOut, TenderSummaryOut


class ReportingRepositoryProtocol(Protocol):
    def get_tender_summary(self, tenant_id: UUID) -> TenderSummaryOut: ...


class SqlAlchemyReportingRepository:
    """Optimized SQL reporting queries using CTEs and conditional aggregates."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_tender_summary(self, tenant_id: UUID) -> TenderSummaryOut:
        now = datetime.now(UTC)
        deadline_horizon = now + timedelta(days=7)

        totals_sql = text(
            """
            WITH scoped AS (
                SELECT status, deadline, last_crawled_at
                FROM public.tenders
                WHERE tenant_id = :tenant_id
            )
            SELECT
                COUNT(*)::int AS total_tenders,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
                COUNT(*) FILTER (WHERE status = 'closed')::int AS closed_count,
                COUNT(*) FILTER (WHERE status = 'amended')::int AS amended_count,
                COUNT(*) FILTER (WHERE status = 'cancelled')::int AS cancelled_count,
                COUNT(*) FILTER (
                    WHERE status = 'open'
                      AND deadline IS NOT NULL
                      AND deadline >= :now_ts
                      AND deadline <= :horizon_ts
                )::int AS closing_within_7_days,
                MAX(last_crawled_at) AS latest_crawled_at
            FROM scoped
            """
        )
        totals_row = (
            self._session.execute(
                totals_sql,
                {
                    "tenant_id": tenant_id,
                    "now_ts": now,
                    "horizon_ts": deadline_horizon,
                },
            )
            .mappings()
            .first()
        )

        portal_sql = text(
            """
            SELECT
                portal_id,
                COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count
            FROM public.tenders
            WHERE tenant_id = :tenant_id
            GROUP BY portal_id
            ORDER BY total DESC, portal_id ASC
            """
        )
        portal_rows = (
            self._session.execute(portal_sql, {"tenant_id": tenant_id}).mappings().all()
        )

        if not totals_row:
            return TenderSummaryOut(
                total_tenders=0,
                open_count=0,
                closed_count=0,
                amended_count=0,
                cancelled_count=0,
                closing_within_7_days=0,
            )

        return TenderSummaryOut(
            total_tenders=int(totals_row["total_tenders"]),
            open_count=int(totals_row["open_count"]),
            closed_count=int(totals_row["closed_count"]),
            amended_count=int(totals_row["amended_count"]),
            cancelled_count=int(totals_row["cancelled_count"]),
            closing_within_7_days=int(totals_row["closing_within_7_days"]),
            latest_crawled_at=totals_row["latest_crawled_at"],
            by_portal=[
                PortalSummaryOut(
                    portal_id=str(row["portal_id"]),
                    total=int(row["total"]),
                    open_count=int(row["open_count"]),
                )
                for row in portal_rows
            ],
        )
