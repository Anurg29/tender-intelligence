from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.deps import get_ingestion_repo, get_reporting_repo, get_tender_repo
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import TenderRecord, TenderSourceRecord
from app.domain.rules import canonicalize_url, collapse_whitespace, normalize_tender_reference
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.reporting_repo import ReportingRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.schemas.tender import (
    TenderCreate,
    TenderDetailOut,
    TenderListOut,
    TenderOut,
    TenderSummaryOut,
)

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _to_tender_out(record: TenderRecord) -> TenderOut:
    return TenderOut(
        id=record.id,
        tenant_id=record.tenant_id,
        source_id=record.source_id,
        portal_id=record.portal_id,
        title=record.title,
        authority=record.authority,
        tender_reference=record.tender_reference,
        notice_url=record.notice_url,
        publish_date=record.publish_date,
        deadline=record.deadline,
        status=record.status,
        raw_metadata=record.raw_metadata,
        first_seen_at=record.first_seen_at,
        last_crawled_at=record.last_crawled_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_tender_detail_out(
    record: TenderRecord, source: TenderSourceRecord | None
) -> TenderDetailOut:
    return TenderDetailOut(
        **_to_tender_out(record).model_dump(),
        source_portal_name=source.portal_name if source else None,
        source_base_url=source.base_url if source else None,
    )


@router.post("", response_model=TenderOut, status_code=status.HTTP_200_OK)
def create_or_import_tender(
    payload: TenderCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> TenderOut:
    """Create or idempotently update a tender record for the authenticated tenant."""
    canonical_url = canonicalize_url(str(payload.notice_url))
    cleaned_title = collapse_whitespace(payload.title)
    tender_ref = normalize_tender_reference(payload.tender_reference, canonical_url, cleaned_title)

    metadata = dict(payload.raw_metadata)
    if payload.document_links:
        metadata["document_links"] = [canonicalize_url(str(u)) for u in payload.document_links]

    record, created = tender_repo.upsert_tender(
        tenant_id=auth.tenant_id,
        source_id=payload.source_id,
        portal_id=payload.portal_id.strip(),
        title=cleaned_title,
        authority=collapse_whitespace(payload.authority) if payload.authority else None,
        tender_reference=tender_ref,
        notice_url=canonical_url,
        publish_date=payload.publish_date,
        deadline=payload.deadline,
        status=payload.status,
        raw_metadata=metadata,
    )
    ingestion_repo.write_audit_log(
        tenant_id=auth.tenant_id,
        actor_id=auth.actor_id,
        action="tender.created" if created else "tender.updated",
        resource_type="tender",
        resource_id=record.id,
        metadata={"portal_id": record.portal_id, "tender_reference": record.tender_reference},
    )
    return _to_tender_out(record)


@router.get("/summary", response_model=TenderSummaryOut)
def get_tenders_summary(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> TenderSummaryOut:
    """Return optimized SQL reporting summary across the authenticated tenant's tenders."""
    return reporting_repo.get_tender_summary(auth.tenant_id)


@router.get("", response_model=TenderListOut)
def list_tenders(
    status_filter: str | None = Query(default=None, alias="status"),
    portal_id: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> TenderListOut:
    """List tenders scoped to the authenticated tenant using keyset pagination."""
    try:
        records, next_cursor, has_more = tender_repo.list_tenders_paginated(
            auth.tenant_id,
            status=status_filter,
            portal_id=portal_id,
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
) -> TenderDetailOut:
    """Return tender details joined with source metadata for the authenticated tenant."""
    result = tender_repo.get_tender_with_source(auth.tenant_id, tender_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )
    record, source = result
    return _to_tender_detail_out(record, source)
