from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.deps import (
    get_document_repo,
    get_http_client,
    get_ingestion_repo,
    get_optional_category_repo,
    get_org_repo,
    get_reporting_repo,
    get_tender_repo,
)
from app.connectors.base import SafeHttpClient
from app.core.auth import AuthContext, get_auth_context
from app.domain.categorizer import classify_tender_category
from app.domain.eligibility import evaluate_tender_eligibility
from app.domain.models import PortalRecord, TenderRecord
from app.domain.pdf_extractor import extract_requirements_from_chunks
from app.domain.rules import canonicalize_url, collapse_whitespace, normalize_tender_reference
from app.repositories.category_repo import CategoryRepositoryProtocol
from app.repositories.document_repo import DocumentRepositoryProtocol
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.org_repo import OrganizationRepositoryProtocol
from app.repositories.reporting_repo import ReportingRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.schemas.alerts import EligibilityCheckOut, TenderEligibilityOut
from app.schemas.tender import (
    TenderActivityCreate,
    TenderCreate,
    TenderDetailOut,
    TenderListOut,
    TenderOut,
    TenderRequirementItemOut,
    TenderRequirementsListOut,
    TenderSuggestionOut,
    TenderSuggestionsListOut,
    TenderSummaryOut,
)
from app.services.live_portal_feed import sync_live_portal_feed

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _to_tender_out(record: TenderRecord) -> TenderOut:
    return TenderOut(
        id=record.id,
        organization_id=record.organization_id,
        portal_id=record.portal_id,
        created_by_user_id=record.created_by_user_id,
        portal_slug=record.portal_slug,
        category=record.category,
        location_state=record.location_state,
        location_city=record.location_city,
        estimated_value_inr=record.estimated_value_inr,
        emd_amount_inr=record.emd_amount_inr,
        is_msme_exempt=record.is_msme_exempt,
        title=record.title,
        issuing_authority=record.issuing_authority,
        reference_number=record.reference_number,
        tender_url=record.tender_url,
        published_at=record.published_at,
        deadline_at=record.deadline_at,
        status=record.status,
        extra_data=record.extra_data,
        first_seen_at=record.first_seen_at,
        last_crawled_at=record.last_crawled_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_tender_detail_out(record: TenderRecord, portal: PortalRecord | None) -> TenderDetailOut:
    return TenderDetailOut(
        **_to_tender_out(record).model_dump(),
        portal_name=portal.name if portal else None,
        portal_listing_url=portal.listing_url if portal else None,
    )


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
    canonical_url = canonicalize_url(str(payload.tender_url))
    cleaned_title = collapse_whitespace(payload.title)
    ref_number = normalize_tender_reference(payload.reference_number, canonical_url, cleaned_title)
    keyword_map = category_repo.get_keyword_map() if category_repo else None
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
    return _to_tender_out(record)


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
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> TenderSummaryOut:
    """Return optimized SQL reporting summary across categories, portals, and MSMEs."""
    return reporting_repo.get_tender_summary(auth.organization_id)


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


@router.get("", response_model=TenderListOut)
def list_tenders(
    status_filter: str | None = Query(default=None, alias="status"),
    portal_slug: str | None = Query(default=None),
    category: str | None = Query(default=None),
    location_state: str | None = Query(default=None),
    msme_exempt: bool | None = Query(default=None),
    max_emd: int | None = Query(default=None, ge=0),
    max_value: int | None = Query(default=None, ge=0),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> TenderListOut:
    """List tenders scoped to organization with category, state, and MSME/EMD filters."""
    try:
        records, next_cursor, has_more = tender_repo.list_tenders_paginated(
            auth.organization_id,
            status=status_filter,
            portal_slug=portal_slug,
            category=category,
            location_state=location_state,
            msme_exempt=msme_exempt,
            max_emd_inr=max_emd,
            max_value_inr=max_value,
            cursor=cursor,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return TenderListOut(
        items=[_to_tender_out(r) for r in records],
        next_cursor=next_cursor,
        has_more=has_more,
        limit=limit,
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
) -> TenderEligibilityOut:
    """Compare tender financial & compliance criteria against the organization vault."""
    result = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    tender, _ = result
    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found."
        )
    report = evaluate_tender_eligibility(tender=tender, org=org)
    return TenderEligibilityOut(
        tender_id=tender.id,
        organization_tier=org.organization_tier,
        overall_score=report.overall_score,
        eligible=report.eligible,
        summary=report.summary,
        checks=[
            EligibilityCheckOut(
                code=c.code,
                label=c.label,
                status=c.status,
                detail=c.detail,
                weight=c.weight,
            )
            for c in report.checks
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
