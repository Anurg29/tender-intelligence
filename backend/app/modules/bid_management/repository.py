from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import BidPacketRecord
from app.shared.database.models import BidPacket


class BidRepositoryProtocol(Protocol):
    def upsert_bid_packet(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        created_by_user_id: UUID | None,
        organization_tier: str,
        required_documents: list[dict[str, Any]],
        generated_sections: dict[str, Any],
        completeness_score: int,
        status: str = "draft",
    ) -> BidPacketRecord: ...

    def get_bid_packet(self, organization_id: UUID, tender_id: UUID) -> BidPacketRecord | None: ...


def _orm_to_bid(row: BidPacket) -> BidPacketRecord:
    return BidPacketRecord(
        id=row.id,
        organization_id=row.organization_id,
        tender_id=row.tender_id,
        created_by_user_id=row.created_by_user_id,
        organization_tier=row.organization_tier,
        required_documents=list(row.required_documents or []),
        generated_sections=dict(row.generated_sections or {}),
        completeness_score=int(row.completeness_score),
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlAlchemyBidRepository:
    """SQLAlchemy repository for generated bid_packets per (organization, tender)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_bid_packet(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        created_by_user_id: UUID | None,
        organization_tier: str,
        required_documents: list[dict[str, Any]],
        generated_sections: dict[str, Any],
        completeness_score: int,
        status: str = "draft",
    ) -> BidPacketRecord:
        existing = self._session.scalars(
            select(BidPacket)
            .where(
                BidPacket.organization_id == organization_id,
                BidPacket.tender_id == tender_id,
            )
            .with_for_update()
        ).first()
        now = datetime.now(UTC)
        if existing is not None:
            existing.created_by_user_id = created_by_user_id or existing.created_by_user_id
            existing.organization_tier = organization_tier
            existing.required_documents = list(required_documents)
            existing.generated_sections = dict(generated_sections)
            existing.completeness_score = completeness_score
            existing.status = status
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_bid(existing)

        row = BidPacket(
            id=uuid4(),
            organization_id=organization_id,
            tender_id=tender_id,
            created_by_user_id=created_by_user_id,
            organization_tier=organization_tier,
            required_documents=list(required_documents),
            generated_sections=dict(generated_sections),
            completeness_score=completeness_score,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_bid(row)

    def get_bid_packet(self, organization_id: UUID, tender_id: UUID) -> BidPacketRecord | None:
        row = self._session.scalars(
            select(BidPacket).where(
                BidPacket.organization_id == organization_id,
                BidPacket.tender_id == tender_id,
            )
        ).first()
        return _orm_to_bid(row) if row else None
