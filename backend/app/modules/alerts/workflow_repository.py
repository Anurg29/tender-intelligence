from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.domain.models import (
    CompanyCertificateRecord,
    DocumentVersionRecord,
    SavedTenderSearchRecord,
    TenderBidDecisionRecord,
)
from app.shared.database.models import (
    CompanyCertificate,
    Document,
    DocumentVersion,
    SavedTenderSearch,
    TenderBidDecision,
)


class WorkflowRepositoryProtocol(Protocol):
    def upsert_decision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        decided_by_user_id: UUID | None,
        bid_decision: str,
        decision_reason: str,
        portal_deadline_verified: bool,
        reviewed_document_version_id: UUID | None = None,
    ) -> TenderBidDecisionRecord: ...

    def get_decision(
        self, organization_id: UUID, tender_id: UUID
    ) -> TenderBidDecisionRecord | None: ...

    def list_recheck_decisions(self, organization_id: UUID) -> list[TenderBidDecisionRecord]: ...

    def mark_tender_recheck_required(self, organization_id: UUID, tender_id: UUID) -> None: ...

    def clear_tender_recheck_required(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        reviewed_document_version_id: UUID | None = None,
    ) -> None: ...

    def create_certificate(
        self,
        *,
        organization_id: UUID,
        uploaded_by_user_id: UUID | None,
        certificate_type: str,
        certificate_title: str,
        file_name: str,
        file_type: str,
        file_checksum: str,
        file_path: str,
        verification_status: str = "verified",
        review_notes: str | None = None,
        expires_at: datetime | None = None,
    ) -> CompanyCertificateRecord: ...

    def list_certificates(self, organization_id: UUID) -> list[CompanyCertificateRecord]: ...

    def get_certificate(
        self, organization_id: UUID, certificate_id: UUID
    ) -> CompanyCertificateRecord | None: ...

    def update_certificate_status(
        self,
        organization_id: UUID,
        certificate_id: UUID,
        *,
        verification_status: str,
        review_notes: str | None = None,
    ) -> CompanyCertificateRecord | None: ...

    def delete_certificate(self, organization_id: UUID, certificate_id: UUID) -> bool: ...

    def create_saved_search(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        search_name: str,
        search_filters: dict[str, Any],
        alerts_enabled: bool = True,
    ) -> SavedTenderSearchRecord: ...

    def list_saved_searches(self, organization_id: UUID) -> list[SavedTenderSearchRecord]: ...

    def delete_saved_search(self, organization_id: UUID, search_id: UUID) -> bool: ...

    def list_tender_versions(
        self, organization_id: UUID, tender_id: UUID
    ) -> list[DocumentVersionRecord]: ...


def _orm_to_decision(row: TenderBidDecision) -> TenderBidDecisionRecord:
    return TenderBidDecisionRecord(
        id=row.id,
        organization_id=row.organization_id,
        tender_id=row.tender_id,
        decided_by_user_id=row.decided_by_user_id,
        bid_decision=row.bid_decision,
        decision_reason=row.decision_reason,
        portal_deadline_verified=bool(row.portal_deadline_verified),
        recheck_required=bool(row.recheck_required),
        reviewed_document_version_id=row.reviewed_document_version_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _orm_to_certificate(row: CompanyCertificate) -> CompanyCertificateRecord:
    return CompanyCertificateRecord(
        id=row.id,
        organization_id=row.organization_id,
        uploaded_by_user_id=row.uploaded_by_user_id,
        certificate_type=row.certificate_type,
        certificate_title=row.certificate_title,
        file_name=row.file_name,
        file_type=row.file_type,
        file_checksum=row.file_checksum,
        file_path=row.file_path,
        verification_status=row.verification_status,
        review_notes=row.review_notes,
        expires_at=row.expires_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _orm_to_saved_search(row: SavedTenderSearch) -> SavedTenderSearchRecord:
    return SavedTenderSearchRecord(
        id=row.id,
        organization_id=row.organization_id,
        user_id=row.user_id,
        search_name=row.search_name,
        search_filters=dict(row.search_filters or {}),
        alerts_enabled=bool(row.alerts_enabled),
        created_at=row.created_at,
    )


class SqlAlchemyWorkflowRepository:
    """SQLAlchemy repository for tender decisions, company certificates, searches & versions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_decision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        decided_by_user_id: UUID | None,
        bid_decision: str,
        decision_reason: str,
        portal_deadline_verified: bool,
        reviewed_document_version_id: UUID | None = None,
    ) -> TenderBidDecisionRecord:
        existing = self._session.scalars(
            select(TenderBidDecision)
            .where(
                TenderBidDecision.organization_id == organization_id,
                TenderBidDecision.tender_id == tender_id,
            )
            .with_for_update()
        ).first()
        now = datetime.now(UTC)
        if existing:
            existing.bid_decision = bid_decision
            existing.decision_reason = decision_reason
            existing.portal_deadline_verified = portal_deadline_verified
            existing.recheck_required = False
            if reviewed_document_version_id is not None:
                existing.reviewed_document_version_id = reviewed_document_version_id
            existing.decided_by_user_id = decided_by_user_id
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_decision(existing)

        row = TenderBidDecision(
            organization_id=organization_id,
            tender_id=tender_id,
            decided_by_user_id=decided_by_user_id,
            bid_decision=bid_decision,
            decision_reason=decision_reason,
            portal_deadline_verified=portal_deadline_verified,
            recheck_required=False,
            reviewed_document_version_id=reviewed_document_version_id,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_decision(row)

    def get_decision(
        self, organization_id: UUID, tender_id: UUID
    ) -> TenderBidDecisionRecord | None:
        row = self._session.scalars(
            select(TenderBidDecision).where(
                TenderBidDecision.organization_id == organization_id,
                TenderBidDecision.tender_id == tender_id,
            )
        ).first()
        return _orm_to_decision(row) if row else None

    def list_recheck_decisions(self, organization_id: UUID) -> list[TenderBidDecisionRecord]:
        rows = self._session.scalars(
            select(TenderBidDecision)
            .where(
                TenderBidDecision.organization_id == organization_id,
                TenderBidDecision.recheck_required.is_(True),
            )
            .order_by(TenderBidDecision.updated_at.desc())
        ).all()
        return [_orm_to_decision(r) for r in rows]

    def mark_tender_recheck_required(self, organization_id: UUID, tender_id: UUID) -> None:
        self._session.execute(
            update(TenderBidDecision)
            .where(
                TenderBidDecision.organization_id == organization_id,
                TenderBidDecision.tender_id == tender_id,
            )
            .values(recheck_required=True, updated_at=datetime.now(UTC))
        )
        self._session.flush()

    def clear_tender_recheck_required(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        reviewed_document_version_id: UUID | None = None,
    ) -> None:
        values: dict[str, Any] = {"recheck_required": False, "updated_at": datetime.now(UTC)}
        if reviewed_document_version_id is not None:
            values["reviewed_document_version_id"] = reviewed_document_version_id
        self._session.execute(
            update(TenderBidDecision)
            .where(
                TenderBidDecision.organization_id == organization_id,
                TenderBidDecision.tender_id == tender_id,
            )
            .values(**values)
        )
        self._session.flush()

    def create_certificate(
        self,
        *,
        organization_id: UUID,
        uploaded_by_user_id: UUID | None,
        certificate_type: str,
        certificate_title: str,
        file_name: str,
        file_type: str,
        file_checksum: str,
        file_path: str,
        verification_status: str = "verified",
        review_notes: str | None = None,
        expires_at: datetime | None = None,
    ) -> CompanyCertificateRecord:
        row = CompanyCertificate(
            organization_id=organization_id,
            uploaded_by_user_id=uploaded_by_user_id,
            certificate_type=certificate_type,
            certificate_title=certificate_title,
            file_name=file_name,
            file_type=file_type,
            file_checksum=file_checksum,
            file_path=file_path,
            verification_status=verification_status,
            review_notes=review_notes,
            expires_at=expires_at,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_certificate(row)

    def list_certificates(self, organization_id: UUID) -> list[CompanyCertificateRecord]:
        rows = self._session.scalars(
            select(CompanyCertificate)
            .where(CompanyCertificate.organization_id == organization_id)
            .order_by(CompanyCertificate.created_at.desc())
        ).all()
        return [_orm_to_certificate(r) for r in rows]

    def get_certificate(
        self, organization_id: UUID, certificate_id: UUID
    ) -> CompanyCertificateRecord | None:
        row = self._session.scalars(
            select(CompanyCertificate).where(
                CompanyCertificate.organization_id == organization_id,
                CompanyCertificate.id == certificate_id,
            )
        ).first()
        return _orm_to_certificate(row) if row else None

    def update_certificate_status(
        self,
        organization_id: UUID,
        certificate_id: UUID,
        *,
        verification_status: str,
        review_notes: str | None = None,
    ) -> CompanyCertificateRecord | None:
        row = self._session.scalars(
            select(CompanyCertificate)
            .where(
                CompanyCertificate.organization_id == organization_id,
                CompanyCertificate.id == certificate_id,
            )
            .with_for_update()
        ).first()
        if not row:
            return None
        row.verification_status = verification_status
        if review_notes is not None:
            row.review_notes = review_notes
        row.updated_at = datetime.now(UTC)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_certificate(row)

    def delete_certificate(self, organization_id: UUID, certificate_id: UUID) -> bool:
        res = self._session.execute(
            delete(CompanyCertificate).where(
                CompanyCertificate.organization_id == organization_id,
                CompanyCertificate.id == certificate_id,
            )
        )
        self._session.flush()
        return bool(getattr(res, "rowcount", 0))

    def create_saved_search(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        search_name: str,
        search_filters: dict[str, Any],
        alerts_enabled: bool = True,
    ) -> SavedTenderSearchRecord:
        row = SavedTenderSearch(
            organization_id=organization_id,
            user_id=user_id,
            search_name=search_name,
            search_filters=dict(search_filters),
            alerts_enabled=alerts_enabled,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_saved_search(row)

    def list_saved_searches(self, organization_id: UUID) -> list[SavedTenderSearchRecord]:
        rows = self._session.scalars(
            select(SavedTenderSearch)
            .where(SavedTenderSearch.organization_id == organization_id)
            .order_by(SavedTenderSearch.created_at.desc())
        ).all()
        return [_orm_to_saved_search(r) for r in rows]

    def delete_saved_search(self, organization_id: UUID, search_id: UUID) -> bool:
        res = self._session.execute(
            delete(SavedTenderSearch).where(
                SavedTenderSearch.organization_id == organization_id,
                SavedTenderSearch.id == search_id,
            )
        )
        self._session.flush()
        return bool(getattr(res, "rowcount", 0))

    def list_tender_versions(
        self, organization_id: UUID, tender_id: UUID
    ) -> list[DocumentVersionRecord]:
        stmt = (
            select(DocumentVersion, Document.filename)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(
                Document.organization_id == organization_id,
                Document.tender_id == tender_id,
            )
            .order_by(DocumentVersion.created_at.asc(), DocumentVersion.version_number.asc())
        )
        rows = self._session.execute(stmt).all()
        return [
            DocumentVersionRecord(
                id=ver.id,
                organization_id=ver.organization_id,
                document_id=ver.document_id,
                filename=fname,
                version_number=ver.version_number,
                document_category=ver.document_category,
                page_count=ver.page_count,
                status=ver.status,
                is_current=ver.is_current,
                requires_scan_review=ver.requires_scan_review,
                scan_confidence_score=ver.scan_confidence_score,
                extracted_tender_summary=dict(ver.extracted_tender_summary or {}),
                created_at=ver.created_at,
            )
            for ver, fname in rows
        ]
