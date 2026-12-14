from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.domain.models import TenderRecord
from app.schemas.tender import PortalSummaryOut, TenderSummaryOut


class ReportingRepositoryProtocol(Protocol):
    def get_tender_summary(self, organization_id: UUID) -> TenderSummaryOut: ...

    def get_suggested_tenders(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        limit: int = 10,
    ) -> list[tuple[TenderRecord, int, str]]: ...


class SqlAlchemyReportingRepository:
    """Optimized SQL reporting and activity-driven tender recommendation queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_tender_summary(self, organization_id: UUID) -> TenderSummaryOut:
        now = datetime.now(UTC)
        deadline_horizon = now + timedelta(days=7)

        totals_sql = text(
            """
            WITH scoped AS (
                SELECT status, deadline_at, last_crawled_at
                FROM public.tenders
                WHERE organization_id = :organization_id
            )
            SELECT
                COUNT(*)::int AS total_tenders,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
                COUNT(*) FILTER (WHERE status = 'closed')::int AS closed_count,
                COUNT(*) FILTER (WHERE status = 'amended')::int AS amended_count,
                COUNT(*) FILTER (WHERE status = 'cancelled')::int AS cancelled_count,
                COUNT(*) FILTER (
                    WHERE status = 'open'
                      AND deadline_at IS NOT NULL
                      AND deadline_at >= :now_ts
                      AND deadline_at <= :horizon_ts
                )::int AS closing_within_7_days,
                MAX(last_crawled_at) AS latest_crawled_at
            FROM scoped
            """
        )
        totals_row = (
            self._session.execute(
                totals_sql,
                {
                    "organization_id": organization_id,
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
                portal_slug,
                COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count
            FROM public.tenders
            WHERE organization_id = :organization_id
            GROUP BY portal_slug
            ORDER BY total DESC, portal_slug ASC
            """
        )
        portal_rows = (
            self._session.execute(portal_sql, {"organization_id": organization_id})
            .mappings()
            .all()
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
                    portal_slug=str(row["portal_slug"]),
                    total=int(row["total"]),
                    open_count=int(row["open_count"]),
                )
                for row in portal_rows
            ],
        )

    def get_suggested_tenders(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        limit: int = 10,
    ) -> list[tuple[TenderRecord, int, str]]:
        """Suggest open tenders weighted by the user's viewed/saved authorities and portals."""
        sql = text(
            """
            WITH user_signals AS (
                SELECT
                    t.issuing_authority,
                    t.portal_slug,
                    CASE
                        WHEN a.action = 'tender.saved' THEN 3
                        WHEN a.action = 'tender.viewed' THEN 1
                        ELSE 0
                    END AS weight
                FROM public.activity_logs a
                JOIN public.tenders t ON t.id = a.tender_id
                WHERE a.organization_id = :organization_id
                  AND (:user_id IS NOT NULL AND a.user_id = :user_id)
                  AND a.action IN ('tender.viewed', 'tender.saved')
            ),
            authority_scores AS (
                SELECT issuing_authority, SUM(weight)::int AS score
                FROM user_signals
                WHERE issuing_authority IS NOT NULL
                GROUP BY issuing_authority
            ),
            portal_scores AS (
                SELECT portal_slug, SUM(weight)::int AS score
                FROM user_signals
                GROUP BY portal_slug
            ),
            excluded AS (
                SELECT DISTINCT tender_id
                FROM public.activity_logs
                WHERE organization_id = :organization_id
                  AND (:user_id IS NOT NULL AND user_id = :user_id)
                  AND tender_id IS NOT NULL
                  AND action IN ('tender.dismissed', 'tender.saved', 'tender.viewed')
            )
            SELECT
                t.*,
                (COALESCE(a_sc.score, 0) * 2 + COALESCE(p_sc.score, 0))::int AS match_score,
                CASE
                    WHEN a_sc.score IS NOT NULL THEN 'Matches authority: ' || t.issuing_authority
                    WHEN p_sc.score IS NOT NULL THEN 'Matches active portal: ' || t.portal_slug
                    ELSE 'Recent open tender'
                END AS reason
            FROM public.tenders t
            LEFT JOIN authority_scores a_sc ON a_sc.issuing_authority = t.issuing_authority
            LEFT JOIN portal_scores p_sc ON p_sc.portal_slug = t.portal_slug
            LEFT JOIN excluded ex ON ex.tender_id = t.id
            WHERE t.organization_id = :organization_id
              AND t.status = 'open'
              AND ex.tender_id IS NULL
            ORDER BY match_score DESC, t.last_crawled_at DESC
            LIMIT :limit
            """
        )
        rows = (
            self._session.execute(
                sql,
                {"organization_id": organization_id, "user_id": user_id, "limit": limit},
            )
            .mappings()
            .all()
        )
        results: list[tuple[TenderRecord, int, str]] = []
        for r in rows:
            rec = TenderRecord(
                id=r["id"],
                organization_id=r["organization_id"],
                portal_id=r["portal_id"],
                created_by_user_id=r["created_by_user_id"],
                portal_slug=str(r["portal_slug"]),
                title=str(r["title"]),
                issuing_authority=r["issuing_authority"],
                reference_number=str(r["reference_number"]),
                tender_url=str(r["tender_url"]),
                published_at=r["published_at"],
                deadline_at=r["deadline_at"],
                status=str(r["status"]),
                extra_data=dict(r["extra_data"] or {}),
                first_seen_at=r["first_seen_at"],
                last_crawled_at=r["last_crawled_at"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            results.append((rec, int(r["match_score"]), str(r["reason"])))
        return results
