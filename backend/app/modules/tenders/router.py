from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, time, timedelta
from typing import Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.api.v1.deps import (
    get_document_repo,
    get_http_client,
    get_ingestion_repo,
    get_optional_category_repo,
    get_optional_workflow_repo,
    get_org_repo,
    get_reporting_repo,
    get_tender_repo,
    get_workflow_repo,
)
from app.api.v1.helpers import build_eligibility_out, to_tender_out
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import PortalRecord, TenderBidDecisionRecord, TenderRecord
from app.modules.alerts.schemas import TenderEligibilityOut
from app.modules.alerts.workflow_repository import WorkflowRepositoryProtocol
from app.modules.alerts.workflow_schemas import (
    ActionQueueItemOut,
    ActionQueueOut,
    SavedTenderSearchCreate,
    SavedTenderSearchOut,
    TenderBidDecisionOut,
    TenderBidDecisionRequest,
    TenderUpdateDiffRowOut,
    TenderUpdatesOut,
    TenderVersionSummaryOut,
)
from app.modules.analytics.repository import ReportingRepositoryProtocol
from app.modules.ask_ai.cag_context import invalidate_org_cag_cache
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.documents.parser import extract_requirements_from_chunks
from app.modules.documents.repository import DocumentRepositoryProtocol
from app.modules.eligibility.categorizer import classify_tender_category
from app.modules.eligibility.rules import (
    canonicalize_url,
    collapse_whitespace,
    normalize_tender_reference,
)
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.live_portal_feed import sync_live_portal_feed
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.tenders.schemas import (
    TenderActivityCreate,
    TenderBulkCreate,
    TenderBulkCreateOut,
    TenderBulkItemError,
    TenderCreate,
    TenderDetailOut,
    TenderListOut,
    TenderOut,
    TenderQueryParameters,
    TenderRequirementItemOut,
    TenderRequirementsListOut,
    TenderSuggestionOut,
    TenderSuggestionsListOut,
    TenderSummaryOut,
)
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _to_tender_out(record: TenderRecord) -> TenderOut:
    return to_tender_out(record)


def _to_decision_out(rec: TenderBidDecisionRecord) -> TenderBidDecisionOut:
    return TenderBidDecisionOut(
        id=rec.id,
        organization_id=rec.organization_id,
        tender_id=rec.tender_id,
        decided_by_user_id=rec.decided_by_user_id,
        bid_decision=cast(Literal["bid", "hold", "no_bid"], rec.bid_decision),
        decision_reason=rec.decision_reason,
        portal_deadline_verified=rec.portal_deadline_verified,
        recheck_required=rec.recheck_required,
        reviewed_document_version_id=rec.reviewed_document_version_id,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def _to_tender_detail_out(record: TenderRecord, portal: PortalRecord | None) -> TenderDetailOut:
    return TenderDetailOut(
        **_to_tender_out(record).model_dump(),
        portal_name=portal.name if portal else None,
        portal_listing_url=portal.listing_url if portal else None,
    )


def _upsert_single_tender(
    payload: TenderCreate,
    auth: AuthContext,
    tender_repo: TenderRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    keyword_map: Mapping[str, Sequence[str]] | None,
) -> tuple[TenderRecord, bool]:
    canonical_url = canonicalize_url(str(payload.tender_url))
    cleaned_title = collapse_whitespace(payload.title)
    ref_number = normalize_tender_reference(payload.reference_number, canonical_url, cleaned_title)
    resolved_category = (
        payload.category.strip().lower()
        if payload.category
        else classify_tender_category(cleaned_title, category_keywords=keyword_map)
    )

    extra = dict(payload.extra_data)
    if payload.document_links:
        extra["document_links"] = [canonicalize_url(str(u)) for u in payload.document_links]

    record, created = tender_repo.upsert_tender(
        organization_id=auth.organization_id,
        portal_id=payload.portal_id,
        created_by_user_id=auth.user_id,
        portal_slug=payload.portal_slug.strip(),
        category=resolved_category,
        location_state=payload.location_state.strip() if payload.location_state else None,
        location_city=payload.location_city.strip() if payload.location_city else None,
        estimated_value_inr=payload.estimated_value_inr,
        emd_amount_inr=payload.emd_amount_inr,
        is_msme_exempt=bool(payload.is_msme_exempt),
        title=cleaned_title,
        issuing_authority=(
            collapse_whitespace(payload.issuing_authority) if payload.issuing_authority else None
        ),
        reference_number=ref_number,
        tender_url=canonical_url,
        published_at=payload.published_at,
        deadline_at=payload.deadline_at,
        status=payload.status,
        extra_data=extra,
    )
    ingestion_repo.log_activity(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        action="tender.created" if created else "tender.updated",
        entity_type="tender",
        entity_id=record.id,
        tender_id=record.id,
        portal_id=record.portal_id,
        details={
            "portal_slug": record.portal_slug,
            "category": record.category,
            "reference_number": record.reference_number,
        },
    )
    return record, created


@router.post("", response_model=TenderOut, status_code=status.HTTP_200_OK)
def create_or_import_tender(
    payload: TenderCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
) -> TenderOut:
    """Create or idempotently update a tender record for the authenticated organization."""
    keyword_map = category_repo.get_keyword_map() if category_repo else None
    record, _ = _upsert_single_tender(payload, auth, tender_repo, ingestion_repo, keyword_map)
    invalidate_org_cag_cache(auth.organization_id)
    return _to_tender_out(record)


@router.post("/bulk", response_model=TenderBulkCreateOut, status_code=status.HTTP_200_OK)
def bulk_create_or_import_tenders(
    payload: TenderBulkCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
) -> TenderBulkCreateOut:
    """Create or idempotently update up to 500 tenders in a single request (admin only)."""
    if auth.role.lower() not in {"admin", "dev_operator"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role is required for bulk tender imports.",
        )
    keyword_map = category_repo.get_keyword_map() if category_repo else None
    results: list[TenderOut] = []
    errors: list[TenderBulkItemError] = []
    created_count = 0
    updated_count = 0

    for idx, item in enumerate(payload.items):
        try:
            record, created = _upsert_single_tender(
                item, auth, tender_repo, ingestion_repo, keyword_map
            )
            results.append(_to_tender_out(record))
            if created:
                created_count += 1
            else:
                updated_count += 1
        except Exception as exc:
            errors.append(
                TenderBulkItemError(
                    index=idx,
                    reference_number=item.reference_number,
                    error=str(exc),
                )
            )

    invalidate_org_cag_cache(auth.organization_id)
    return TenderBulkCreateOut(
        total=len(payload.items),
        created=created_count,
        updated=updated_count,
        failed=len(errors),
        items=results,
        errors=errors,
    )


@router.post("/sync-live-portals", status_code=status.HTTP_200_OK)
def sync_live_portals(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
    http_client: SafeHttpClient = Depends(get_http_client),  # noqa: B008
) -> dict[str, int]:
    """Sync live Indian procurement portal feeds (GeM, CPPP, MahaTenders, IREPS, NHAI)."""
    return sync_live_portal_feed(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        tender_repo=tender_repo,
        ingestion_repo=ingestion_repo,
        http_client=http_client,
        category_repo=category_repo,
    )


@router.get("/summary", response_model=TenderSummaryOut)
def get_tenders_summary(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> Response:
    """Return SQL reporting summary with org-scoped L2/L3 cache and ETag."""
    from fastapi.responses import JSONResponse

    from app.shared.cache import etag_matches, get_cache_from_request, make_etag

    cache_key = f"tenders:summary:{auth.organization_id}"
    cache = get_cache_from_request(request)
    payload: dict[str, object] | None = None
    tier = "MISS"
    if cache is not None:
        cached, tier = cache.get(cache_key)
        if isinstance(cached, dict):
            payload = cached

    if payload is None:
        summary = reporting_repo.get_tender_summary(auth.organization_id)
        payload = summary.model_dump(mode="json") if hasattr(summary, "model_dump") else dict(summary)
        if cache is not None:
            cache.set(cache_key, payload, l2_ttl=30, l3_ttl=120)

    etag = make_etag(payload)
    headers = {
        "ETag": etag,
        "Cache-Control": "private, max-age=30, stale-while-revalidate=60",
        "X-Cache-Tier": tier,
    }
    if etag_matches(request, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return JSONResponse(content=payload, headers=headers)


@router.get("/suggestions", response_model=TenderSuggestionsListOut)
def get_tender_suggestions(
    limit: int = Query(default=10, ge=1, le=50),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> TenderSuggestionsListOut:
    """Suggest open tenders matching the small business profile and user activity."""
    ranked = reporting_repo.get_suggested_tenders(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        limit=limit,
    )
    return TenderSuggestionsListOut(
        items=[
            TenderSuggestionOut(tender=_to_tender_out(rec), score=score, reason=reason)
            for rec, score, reason in ranked
        ]
    )


@router.get("/saved-searches", response_model=list[SavedTenderSearchOut])
def list_saved_searches(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> list[SavedTenderSearchOut]:
    """List saved tender discovery searches & alert triggers."""
    return [
        SavedTenderSearchOut(
            id=s.id,
            organization_id=s.organization_id,
            user_id=s.user_id,
            search_name=s.search_name,
            search_filters=s.search_filters,
            alerts_enabled=s.alerts_enabled,
            created_at=s.created_at,
        )
        for s in workflow_repo.list_saved_searches(auth.organization_id)
    ]


@router.post(
    "/saved-searches",
    response_model=SavedTenderSearchOut,
    status_code=status.HTTP_201_CREATED,
)
def create_saved_search(
    payload: SavedTenderSearchCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> SavedTenderSearchOut:
    """Save current discovery filter criteria to generate ongoing tender alerts."""
    rec = workflow_repo.create_saved_search(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        search_name=payload.search_name.strip(),
        search_filters=payload.search_filters,
        alerts_enabled=payload.alerts_enabled,
    )
    return SavedTenderSearchOut(
        id=rec.id,
        organization_id=rec.organization_id,
        user_id=rec.user_id,
        search_name=rec.search_name,
        search_filters=rec.search_filters,
        alerts_enabled=rec.alerts_enabled,
        created_at=rec.created_at,
    )


@router.delete("/saved-searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(
    search_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> None:
    if not workflow_repo.delete_saved_search(auth.organization_id, search_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved search not found.")


@router.get("/action-queue", response_model=ActionQueueOut)
def get_dashboard_action_queue(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> ActionQueueOut:
    """Return deep-linked urgent tasks (changed deadlines, missing certificates, rechecks)."""
    items: list[ActionQueueItemOut] = []
    tenders, _, _ = tender_repo.list_tenders_paginated(auth.organization_id, limit=50)
    tender_map = {t.id: t for t in tenders}

    for dec in workflow_repo.list_recheck_decisions(auth.organization_id):
        t = tender_map.get(dec.tender_id)
        if t:
            items.append(
                ActionQueueItemOut(
                    id=f"recheck:{t.id}",
                    kind="recheck_decision",
                    severity="warning",
                    title=f"Corrigendum requires recheck: {t.title}",
                    detail=(
                        f"Previous decision '{dec.bid_decision}' needs review after notice update."
                    ),
                    tender_id=t.id,
                    target_tab="updates",
                    created_at=dec.updated_at,
                )
            )

    now = datetime.now(UTC)
    horizon = now + timedelta(days=7)
    for t in tenders:
        if t.status == "open" and t.deadline_at and now <= t.deadline_at <= horizon:
            items.append(
                ActionQueueItemOut(
                    id=f"deadline:{t.id}",
                    kind="changed_deadline",
                    severity="warning",
                    title=f"Closing soon: {t.title}",
                    detail=(
                        f"Verify deadline {t.deadline_at.strftime('%d %b %Y')} on {t.portal_slug}."
                    ),
                    tender_id=t.id,
                    target_tab="updates",
                    created_at=t.deadline_at,
                )
            )

    org = org_repo.get_organization(auth.organization_id)
    certs = workflow_repo.list_certificates(auth.organization_id)
    has_reg_cert = any(
        c.certificate_type in ("contractor_registration", "gst_cert")
        and c.verification_status == "verified"
        for c in certs
    )
    if org and not has_reg_cert and tenders:
        lead = tenders[0]
        items.append(
            ActionQueueItemOut(
                id=f"cert:{lead.id}",
                kind="missing_certificate",
                severity="info",
                title=f"Link company certificate for {lead.title}",
                detail="Upload contractor registration / statutory certificate in Eligibility.",
                tender_id=lead.id,
                target_tab="eligibility",
                created_at=now,
            )
        )

    return ActionQueueOut(items=items[:20], total=len(items))


@router.get("", response_model=TenderListOut)
def list_tenders(
    params: TenderQueryParameters = Depends(),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> TenderListOut:
    """List tenders using TenderQueryParameters (page_number/page_size) or cursor/limit."""
    effective_q = params.search_term or params.q
    effective_max_emd = params.max_emd_inr if params.max_emd_inr is not None else params.max_emd
    effective_max_value = (
        params.max_value_inr if params.max_value_inr is not None else params.max_value
    )
    effective_sort: Literal["recent", "closing_soon"] = (
        "closing_soon"
        if (params.sort == "closing_soon" or params.sort_by == "deadline_at")
        else "recent"
    )
    deadline_from_dt = (
        datetime.combine(params.deadline_from, time.min, tzinfo=UTC)
        if params.deadline_from
        else None
    )
    deadline_to_dt = (
        datetime.combine(params.deadline_to, time.max, tzinfo=UTC)
        if params.deadline_to
        else None
    )
    try:
        use_cursor_mode = params.cursor is not None or (
            params.limit is not None and params.page is None
        )
        if not use_cursor_mode:
            effective_page = params.page or params.page_number
            effective_size = params.page_size or params.limit or 10
            all_records, _, _ = tender_repo.list_tenders_paginated(
                auth.organization_id,
                status=params.status,
                portal_slug=params.portal_slug,
                category=params.category,
                location_state=params.location_state,
                location_city=params.location_city,
                q=effective_q,
                saved_only=params.saved_only,
                user_id=auth.user_id,
                sort=effective_sort,
                msme_exempt=params.msme_exempt,
                max_emd_inr=effective_max_emd,
                max_value_inr=effective_max_value,
                deadline_from=deadline_from_dt,
                deadline_to=deadline_to_dt,
                cursor=None,
                limit=1000,
            )
            total = len(all_records)
            total_pages = max(1, (total + effective_size - 1) // effective_size)
            start = (effective_page - 1) * effective_size
            return TenderListOut(
                items=[_to_tender_out(r) for r in all_records[start : start + effective_size]],
                page_number=effective_page,
                page_size=effective_size,
                total_count=total,
                total_pages=total_pages,
                has_previous=effective_page > 1,
                has_next=effective_page < total_pages,
                next_cursor=None,
                has_more=effective_page < total_pages,
                limit=effective_size,
                page=effective_page,
                total=total,
            )

        effective_limit = params.limit or params.page_size or 50
        records, next_cursor, has_more = tender_repo.list_tenders_paginated(
            auth.organization_id,
            status=params.status,
            portal_slug=params.portal_slug,
            category=params.category,
            location_state=params.location_state,
            location_city=params.location_city,
            q=effective_q,
            saved_only=params.saved_only,
            user_id=auth.user_id,
            sort=effective_sort,
            msme_exempt=params.msme_exempt,
            max_emd_inr=effective_max_emd,
            max_value_inr=effective_max_value,
            deadline_from=deadline_from_dt,
            deadline_to=deadline_to_dt,
            cursor=params.cursor,
            limit=effective_limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return TenderListOut(
        items=[_to_tender_out(r) for r in records],
        page_number=1,
        page_size=effective_limit,
        has_previous=False,
        has_next=has_more,
        next_cursor=next_cursor,
        has_more=has_more,
        limit=effective_limit,
    )


@router.get("/{tender_id}", response_model=TenderDetailOut)
def get_tender(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> TenderDetailOut:
    """Return tender details joined with portal metadata and record view activity."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )
    record, portal = result
    if auth.user_id is not None:
        ingestion_repo.log_activity(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            action="tender.viewed",
            entity_type="tender",
            entity_id=record.id,
            tender_id=record.id,
            portal_id=record.portal_id,
        )
    return _to_tender_detail_out(record, portal)


@router.post("/{tender_id}/activity", status_code=status.HTTP_201_CREATED)
def record_tender_activity(
    tender_id: UUID,
    payload: TenderActivityCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> dict[str, str]:
    """Record explicit user interaction (viewed, saved, dismissed) on a tender."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )
    record, _ = result
    action_name = f"tender.{payload.action}"
    ingestion_repo.log_activity(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        action=action_name,
        entity_type="tender",
        entity_id=record.id,
        tender_id=record.id,
        portal_id=record.portal_id,
        details=payload.details,
    )
    return {"status": "recorded", "action": action_name}


@router.get("/{tender_id}/eligibility", response_model=TenderEligibilityOut)
def check_tender_eligibility(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_workflow_repo
    ),
) -> TenderEligibilityOut:
    """Compare tender financial & compliance criteria against Organization Vault + Certificates."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    tender, _ = result
    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found."
        )
    certs = workflow_repo.list_certificates(auth.organization_id) if workflow_repo else []
    versions = (
        workflow_repo.list_tender_versions(auth.organization_id, tender_id)
        if workflow_repo
        else []
    )
    min_turnover = None
    for ver in reversed(versions):
        val = ver.extracted_tender_summary.get("min_turnover_inr")
        if isinstance(val, int):
            min_turnover = val
            break
    decision = (
        workflow_repo.get_decision(auth.organization_id, tender_id) if workflow_repo else None
    )
    docs = doc_repo.list_documents(auth.organization_id, tender_id=tender_id)
    return build_eligibility_out(
        tender=tender,
        org=org,
        certificates=certs,
        extracted_min_turnover_inr=min_turnover,
        recheck_required=decision.recheck_required if decision else False,
        based_on_documents=[d.filename for d in docs],
    )


@router.post("/{tender_id}/eligibility/recheck", response_model=TenderEligibilityOut)
def recheck_tender_eligibility(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> TenderEligibilityOut:
    """Re-run eligibility against latest corrigendum/certificates and clear recheck_required."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    tender, _ = result
    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found."
        )
    versions = workflow_repo.list_tender_versions(auth.organization_id, tender_id)
    latest_ver_id = versions[-1].id if versions else None
    workflow_repo.clear_tender_recheck_required(
        auth.organization_id,
        tender_id,
        reviewed_document_version_id=latest_ver_id,
    )
    min_turnover = None
    for ver in reversed(versions):
        val = ver.extracted_tender_summary.get("min_turnover_inr")
        if isinstance(val, int):
            min_turnover = val
            break
    ingestion_repo.log_activity(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        action="eligibility.rechecked",
        entity_type="tender",
        entity_id=tender_id,
        tender_id=tender_id,
    )
    certs = workflow_repo.list_certificates(auth.organization_id)
    docs = doc_repo.list_documents(auth.organization_id, tender_id=tender_id)
    return build_eligibility_out(
        tender=tender,
        org=org,
        certificates=certs,
        extracted_min_turnover_inr=min_turnover,
        recheck_required=False,
        based_on_documents=[d.filename for d in docs],
    )


@router.get("/{tender_id}/decision", response_model=TenderBidDecisionOut | None)
def get_tender_bid_decision(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> TenderBidDecisionOut | None:
    """Get recorded Bid / Hold / No-Bid decision for this tender."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    rec = workflow_repo.get_decision(auth.organization_id, tender_id)
    return _to_decision_out(rec) if rec else None


@router.post("/{tender_id}/decision", response_model=TenderBidDecisionOut)
def record_tender_bid_decision(
    tender_id: UUID,
    payload: TenderBidDecisionRequest,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> TenderBidDecisionOut:
    """Record explicit Bid / Hold / No-Bid decision with reason & official portal verification."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    versions = workflow_repo.list_tender_versions(auth.organization_id, tender_id)
    latest_ver_id = versions[-1].id if versions else None
    rec = workflow_repo.upsert_decision(
        organization_id=auth.organization_id,
        tender_id=tender_id,
        decided_by_user_id=auth.user_id,
        bid_decision=payload.bid_decision,
        decision_reason=payload.decision_reason.strip(),
        portal_deadline_verified=payload.portal_deadline_verified,
        reviewed_document_version_id=latest_ver_id,
    )
    ingestion_repo.log_activity(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        action=f"decision.{payload.bid_decision}",
        entity_type="tender_bid_decision",
        entity_id=rec.id,
        tender_id=tender_id,
        details={"portal_deadline_verified": payload.portal_deadline_verified},
    )
    return _to_decision_out(rec)


@router.get("/{tender_id}/updates", response_model=TenderUpdatesOut)
def get_tender_version_updates(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> TenderUpdatesOut:
    """Compare original notice V1 against approved Corrigendum / revised versions."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    versions = workflow_repo.list_tender_versions(auth.organization_id, tender_id)
    decision = workflow_repo.get_decision(auth.organization_id, tender_id)
    recheck_required = bool(decision.recheck_required) if decision else False

    diffs: list[TenderUpdateDiffRowOut] = []
    latest_amendment: str | None = None
    if len(versions) >= 2:
        v1 = versions[0].extracted_tender_summary
        latest_ver = versions[-1]
        v_new = latest_ver.extracted_tender_summary
        if latest_ver.document_category == "corrigendum" or latest_ver.version_number > 1:
            latest_amendment = latest_ver.filename

        compare_fields = (
            ("Closing date", "deadline_at"),
            ("Minimum average turnover", "min_turnover_inr"),
            ("Estimated cost", "estimated_value_inr"),
            ("EMD amount", "emd_amount_inr"),
        )
        for label, key in compare_fields:
            old_val = v1.get(key)
            new_val = v_new.get(key)
            if old_val is None and new_val is None:
                continue
            old_str = str(old_val) if old_val is not None else "Not specified"
            new_str = str(new_val) if new_val is not None else "Not specified"
            diffs.append(
                TenderUpdateDiffRowOut(
                    field=label,
                    original_value=old_str,
                    updated_value=new_str,
                    changed=old_str != new_str,
                )
            )
    changed_count = sum(1 for d in diffs if d.changed)
    amend_name = latest_amendment or "latest update"
    banner = (
        f"The previous check is out of date. {changed_count} field(s) changed in {amend_name}."
        if (recheck_required or changed_count > 0)
        else None
    )
    return TenderUpdatesOut(
        tender_id=tender_id,
        recheck_required=recheck_required or changed_count > 0,
        out_of_date_banner=banner,
        latest_amendment_filename=latest_amendment,
        diffs=diffs,
        versions=[
            TenderVersionSummaryOut(
                version_id=v.id,
                document_id=v.document_id,
                filename=v.filename,
                version_number=v.version_number,
                document_category=v.document_category,
                is_current=v.is_current,
                requires_scan_review=v.requires_scan_review,
                scan_confidence_score=v.scan_confidence_score,
                created_at=v.created_at,
            )
            for v in versions
        ],
    )


@router.get("/{tender_id}/requirements", response_model=TenderRequirementsListOut)
def get_tender_extracted_requirements(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
) -> TenderRequirementsListOut:
    """Return extracted financial, experience, technical & risk clauses from indexed tender docs."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    chunks = doc_repo.list_tender_chunks(auth.organization_id, tender_id, limit=150)
    reqs = extract_requirements_from_chunks(chunks)
    return TenderRequirementsListOut(
        tender_id=tender_id,
        items=[
            TenderRequirementItemOut(
                category=r.category,
                title=r.title,
                detail=r.detail,
                page_number=r.page_number,
                severity=r.severity,
            )
            for r in reqs
        ],
    )
