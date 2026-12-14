from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.deps import get_ingestion_repo, get_reporting_repo, get_tender_repo
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import PortalRecord, TenderRecord
from app.domain.rules import canonicalize_url, collapse_whitespace, normalize_tender_reference
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.reporting_repo import ReportingRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.schemas.tender import (
    TenderActivityCreate,
    TenderCreate,
    TenderDetailOut,
    TenderListOut,
    TenderOut,
    TenderSuggestionOut,
    TenderSuggestionsListOut,
    TenderSummaryOut,
)

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _to_tender_out(record: TenderRecord) -> TenderOut:
    return TenderOut(
        id=record.id,
        organization_id=record.organization_id,
        portal_id=record.portal_id,
        created_by_user_id=record.created_by_user_id,
        portal_slug=record.portal_slug,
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
) -> TenderOut:
    """Create or idempotently update a tender record for the authenticated organization."""
    canonical_url = canonicalize_url(str(payload.tender_url))
    cleaned_title = collapse_whitespace(payload.title)
    ref_number = normalize_tender_reference(payload.reference_number, canonical_url, cleaned_title)

    extra = dict(payload.extra_data)
    if payload.document_links:
        extra["document_links"] = [canonicalize_url(str(u)) for u in payload.document_links]

    record, created = tender_repo.upsert_tender(
        organization_id=auth.organization_id,
        portal_id=payload.portal_id,
        created_by_user_id=auth.user_id,
        portal_slug=payload.portal_slug.strip(),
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
        details={"portal_slug": record.portal_slug, "reference_number": record.reference_number},
    )
    return _to_tender_out(record)


@router.get("/summary", response_model=TenderSummaryOut)
def get_tenders_summary(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> TenderSummaryOut:
    """Return optimized SQL reporting summary across the organization's tenders."""
    return reporting_repo.get_tender_summary(auth.organization_id)


@router.get("/suggestions", response_model=TenderSuggestionsListOut)
def get_tender_suggestions(
    limit: int = Query(default=10, ge=1, le=50),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> TenderSuggestionsListOut:
    """Suggest open tenders personalized from the user's recorded activity."""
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
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> TenderListOut:
    """List tenders scoped to the authenticated organization using keyset pagination."""
    try:
        records, next_cursor, has_more = tender_repo.list_tenders_paginated(
            auth.organization_id,
            status=status_filter,
            portal_slug=portal_slug,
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
