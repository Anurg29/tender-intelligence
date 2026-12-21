from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.domain.models import TenderRecord
from app.modules.alerts.schemas import AlertItemOut, AlertsListOut
from app.modules.tenders.schemas import (
    BudgetBracketSummaryOut,
    CategorySummaryOut,
    PortalSummaryOut,
    TenderSummaryOut,
)


class ReportingRepositoryProtocol(Protocol):
    def get_tender_summary(self, organization_id: UUID) -> TenderSummaryOut: ...

    def get_suggested_tenders(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        limit: int = 10,
    ) -> list[tuple[TenderRecord, int, str]]: ...

    def get_alerts(self, organization_id: UUID, *, limit: int = 20) -> AlertsListOut: ...


class SqlAlchemyReportingRepository:
    """Optimized SQL reporting and MSME + activity-driven tender recommendations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_tender_summary(self, organization_id: UUID) -> TenderSummaryOut:
        now = datetime.now(UTC)
        deadline_horizon = now + timedelta(days=7)

        totals_sql = text(
            """
            WITH scoped AS (
                SELECT status, deadline_at, last_crawled_at, is_msme_exempt
                FROM public.tenders
                WHERE organization_id = :organization_id
            )
            SELECT
                COUNT(*)::int AS total_tenders,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
                COUNT(*) FILTER (WHERE status = 'closed')::int AS closed_count,
                COUNT(*) FILTER (WHERE status = 'amended')::int AS amended_count,
                COUNT(*) FILTER (WHERE status = 'cancelled')::int AS cancelled_count,
                COUNT(*) FILTER (WHERE is_msme_exempt = true)::int AS msme_exempt_count,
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

        category_sql = text(
            """
            SELECT
                category,
                COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
                COUNT(*) FILTER (WHERE is_msme_exempt = true)::int AS msme_exempt_count
            FROM public.tenders
            WHERE organization_id = :organization_id
            GROUP BY category
            ORDER BY total DESC, category ASC
            """
        )
        category_rows = (
            self._session.execute(category_sql, {"organization_id": organization_id})
            .mappings()
            .all()
        )

        budget_sql = text(
            """
            SELECT
                CASE
                    WHEN estimated_value_inr IS NULL THEN 'unspecified'
                    WHEN estimated_value_inr < 2500000 THEN 'under_25l'
                    WHEN estimated_value_inr < 10000000 THEN '25l_to_1cr'
                    WHEN estimated_value_inr < 100000000 THEN '1cr_to_10cr'
                    ELSE 'above_10cr'
                END AS bracket_key,
                COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE is_msme_exempt = true)::int AS msme_exempt_count
            FROM public.tenders
            WHERE organization_id = :organization_id
            GROUP BY bracket_key
            """
        )
        budget_rows = (
            self._session.execute(budget_sql, {"organization_id": organization_id})
            .mappings()
            .all()
        )
        bracket_labels = {
            "under_25l": "Under ₹25 Lakh (Micro/Small)",
            "25l_to_1cr": "₹25 Lakh – ₹1 Cr",
            "1cr_to_10cr": "₹1 Cr – ₹10 Cr",
            "above_10cr": "Above ₹10 Cr",
            "unspecified": "Value Unspecified",
        }
        bracket_order = ["under_25l", "25l_to_1cr", "1cr_to_10cr", "above_10cr", "unspecified"]
        budget_by_key = {str(r["bracket_key"]): r for r in budget_rows}

        if not totals_row:
            return TenderSummaryOut(
                total_tenders=0,
                open_count=0,
                closed_count=0,
                amended_count=0,
                cancelled_count=0,
                closing_within_7_days=0,
                msme_exempt_count=0,
            )

        return TenderSummaryOut(
            total_tenders=int(totals_row["total_tenders"]),
            open_count=int(totals_row["open_count"]),
            closed_count=int(totals_row["closed_count"]),
            amended_count=int(totals_row["amended_count"]),
            cancelled_count=int(totals_row["cancelled_count"]),
            closing_within_7_days=int(totals_row["closing_within_7_days"]),
            msme_exempt_count=int(totals_row["msme_exempt_count"]),
            latest_crawled_at=totals_row["latest_crawled_at"],
            by_portal=[
                PortalSummaryOut(
                    portal_slug=str(row["portal_slug"]),
                    total=int(row["total"]),
                    open_count=int(row["open_count"]),
                )
                for row in portal_rows
            ],
            by_category=[
                CategorySummaryOut(
                    category=str(row["category"]),
                    total=int(row["total"]),
                    open_count=int(row["open_count"]),
                    msme_exempt_count=int(row["msme_exempt_count"]),
                )
                for row in category_rows
            ],
            by_budget_bracket=[
                BudgetBracketSummaryOut(
                    bracket_key=key,
                    label=bracket_labels[key],
                    total=int(budget_by_key[key]["total"]),
                    msme_exempt_count=int(budget_by_key[key]["msme_exempt_count"]),
                )
                for key in bracket_order
                if key in budget_by_key
            ],
        )

    def get_suggested_tenders(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        limit: int = 10,
    ) -> list[tuple[TenderRecord, int, str]]:
        """Rank open tenders combining MSME business profile and user activity signals."""
        sql = text(
            """
            WITH org_profile AS (
                SELECT
                    business_categories,
                    preferred_states,
                    is_msme_registered,
                    max_emd_inr
                FROM public.organizations
                WHERE id = :organization_id
            ),
            user_signals AS (
                SELECT
                    t.issuing_authority,
                    t.portal_slug,
                    t.category,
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
            cat_scores AS (
                SELECT category, SUM(weight)::int AS score
                FROM user_signals
                GROUP BY category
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
                (
                    COALESCE(a_sc.score, 0) * 2
                    + COALESCE(p_sc.score, 0)
                    + COALESCE(c_sc.score, 0) * 2
                    + CASE
                        WHEN t.category = ANY(COALESCE(op.business_categories, '{}'))
                        THEN 5 ELSE 0
                    END
                    + CASE
                        WHEN t.location_state = ANY(COALESCE(op.preferred_states, '{}'))
                        THEN 3 ELSE 0
                    END
                    + CASE WHEN op.is_msme_registered AND t.is_msme_exempt THEN 4 ELSE 0 END
                    + CASE
                        WHEN op.max_emd_inr IS NOT NULL
                            AND t.emd_amount_inr IS NOT NULL
                            AND t.emd_amount_inr <= op.max_emd_inr
                        THEN 2 ELSE 0
                    END
                )::int AS match_score,
                CASE
                    WHEN t.category = ANY(COALESCE(op.business_categories, '{}'))
                        AND op.is_msme_registered
                        AND t.is_msme_exempt
                        THEN 'Matches your category (' || t.category || ') + MSME EMD Exempt'
                    WHEN t.category = ANY(COALESCE(op.business_categories, '{}'))
                        THEN 'Matches your category: ' || t.category
                    WHEN op.is_msme_registered AND t.is_msme_exempt
                        THEN 'MSME EMD Exempt opportunity'
                    WHEN a_sc.score IS NOT NULL THEN 'Matches authority: ' || t.issuing_authority
                    WHEN c_sc.score IS NOT NULL THEN 'Matches viewed category: ' || t.category
                    WHEN p_sc.score IS NOT NULL THEN 'Matches active portal: ' || t.portal_slug
                    ELSE 'Recent open tender'
                END AS reason
            FROM public.tenders t
            LEFT JOIN org_profile op ON true
            LEFT JOIN authority_scores a_sc ON a_sc.issuing_authority = t.issuing_authority
            LEFT JOIN portal_scores p_sc ON p_sc.portal_slug = t.portal_slug
            LEFT JOIN cat_scores c_sc ON c_sc.category = t.category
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
                category=str(r["category"]),
                location_state=r["location_state"],
                location_city=r["location_city"],
                estimated_value_inr=r["estimated_value_inr"],
                emd_amount_inr=r["emd_amount_inr"],
                is_msme_exempt=bool(r["is_msme_exempt"]),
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

    def get_alerts(self, organization_id: UUID, *, limit: int = 20) -> AlertsListOut:
        now = datetime.now(UTC)
        horizon = now + timedelta(days=7)

        deadlines_sql = text(
            """
            SELECT id, title, reference_number, deadline_at
            FROM public.tenders
            WHERE organization_id = :organization_id
              AND status = 'open'
              AND deadline_at IS NOT NULL
              AND deadline_at >= :now_ts
              AND deadline_at <= :horizon_ts
            ORDER BY deadline_at ASC
            LIMIT :limit
            """
        )
        dl_rows = (
            self._session.execute(
                deadlines_sql,
                {
                    "organization_id": organization_id,
                    "now_ts": now,
                    "horizon_ts": horizon,
                    "limit": limit,
                },
            )
            .mappings()
            .all()
        )
        items: list[AlertItemOut] = []
        for r in dl_rows:
            dl = r["deadline_at"]
            items.append(
                AlertItemOut(
                    id=f"deadline:{r['id']}",
                    kind="deadline",
                    severity="warning",
                    title=f"Upcoming Deadline: {r['title']}",
                    detail=f"Ref {r['reference_number']} closes on {dl.strftime('%d %b %Y')}",
                    tender_id=r["id"],
                    created_at=dl,
                )
            )

        act_sql = text(
            """
            SELECT id, action, entity_type, tender_id, details, created_at
            FROM public.activity_logs
            WHERE organization_id = :organization_id
              AND action IN (
                  'website.updated',
                  'document.uploaded',
                  'bid.generated',
                  'crawl.succeeded'
              )
            ORDER BY created_at DESC
            LIMIT :limit
            """
        )
        act_rows = (
            self._session.execute(
                act_sql,
                {"organization_id": organization_id, "limit": limit},
            )
            .mappings()
            .all()
        )
        for r in act_rows:
            action = str(r["action"])
            kind = "sync" if action == "website.updated" else "activity"
            severity = "warning" if action == "website.updated" else "info"
            details = dict(r["details"] or {})
            items.append(
                AlertItemOut(
                    id=f"act:{r['id']}",
                    kind=kind,
                    severity=severity,
                    title=action.replace(".", " ").title(),
                    detail=(
                        str(
                            details.get("filename")
                            or details.get("website_url")
                            or details.get("portal_slug")
                            or action
                        )
                    ),
                    tender_id=r["tender_id"],
                    created_at=r["created_at"],
                )
            )

        items.sort(key=lambda it: it.created_at, reverse=True)
        trimmed = items[:limit]
        return AlertsListOut(items=trimmed, total=len(trimmed))
