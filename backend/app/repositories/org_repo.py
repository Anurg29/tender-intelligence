from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Organization
from app.domain.models import OrganizationRecord


class OrganizationRepositoryProtocol(Protocol):
    def get_organization(self, organization_id: UUID) -> OrganizationRecord | None: ...

    def update_profile(
        self,
        organization_id: UUID,
        *,
        name: str | None = None,
        business_categories: list[str] | None = None,
        preferred_states: list[str] | None = None,
        annual_turnover_inr: int | None = None,
        is_msme_registered: bool | None = None,
        max_emd_inr: int | None = None,
    ) -> OrganizationRecord: ...


def _orm_to_org(org: Organization) -> OrganizationRecord:
    return OrganizationRecord(
        id=org.id,
        name=org.name,
        business_categories=list(org.business_categories or []),
        preferred_states=list(org.preferred_states or []),
        annual_turnover_inr=org.annual_turnover_inr,
        is_msme_registered=bool(org.is_msme_registered),
        max_emd_inr=org.max_emd_inr,
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


class SqlAlchemyOrgRepository:
    """SQLAlchemy 2.0 ORM repository for small-business organization profiles."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_organization(self, organization_id: UUID) -> OrganizationRecord | None:
        org = self._session.scalars(
            select(Organization).where(Organization.id == organization_id)
        ).first()
        return _orm_to_org(org) if org else None

    def update_profile(
        self,
        organization_id: UUID,
        *,
        name: str | None = None,
        business_categories: list[str] | None = None,
        preferred_states: list[str] | None = None,
        annual_turnover_inr: int | None = None,
        is_msme_registered: bool | None = None,
        max_emd_inr: int | None = None,
    ) -> OrganizationRecord:
        org = self._session.scalars(
            select(Organization).where(Organization.id == organization_id).with_for_update()
        ).first()
        if not org:
            raise LookupError(f"Organization {organization_id} not found.")

        if name is not None:
            org.name = name.strip()
        if business_categories is not None:
            org.business_categories = [c.strip().lower() for c in business_categories if c.strip()]
        if preferred_states is not None:
            org.preferred_states = [s.strip() for s in preferred_states if s.strip()]
        if annual_turnover_inr is not None:
            org.annual_turnover_inr = annual_turnover_inr
        if is_msme_registered is not None:
            org.is_msme_registered = is_msme_registered
        if max_emd_inr is not None:
            org.max_emd_inr = max_emd_inr
        org.updated_at = datetime.now(UTC)

        self._session.flush()
        self._session.refresh(org)
        return _orm_to_org(org)
