from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import OrganizationRecord
from app.shared.database.models import Organization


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
        organization_tier: str | None = None,
        gst_number: str | None = None,
        pan_number: str | None = None,
        udyam_number: str | None = None,
        registered_address: str | None = None,
        signatory_name: str | None = None,
        signatory_designation: str | None = None,
        contact_email: str | None = None,
        contact_phone: str | None = None,
        registered_city: str | None = None,
        registered_state: str | None = None,
        registered_postal_code: str | None = None,
        registered_country: str | None = None,
        website_url: str | None = None,
        organization_size: str | None = None,
        business_description: str | None = None,
        certifications: list[str] | None = None,
        past_projects: list[dict[str, Any]] | None = None,
    ) -> OrganizationRecord: ...


def apply_org_profile_updates(
    target: Any,
    *,
    name: str | None = None,
    business_categories: list[str] | None = None,
    preferred_states: list[str] | None = None,
    annual_turnover_inr: int | None = None,
    is_msme_registered: bool | None = None,
    max_emd_inr: int | None = None,
    organization_tier: str | None = None,
    gst_number: str | None = None,
    pan_number: str | None = None,
    udyam_number: str | None = None,
    registered_address: str | None = None,
    signatory_name: str | None = None,
    signatory_designation: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    registered_city: str | None = None,
    registered_state: str | None = None,
    registered_postal_code: str | None = None,
    registered_country: str | None = None,
    website_url: str | None = None,
    organization_size: str | None = None,
    business_description: str | None = None,
    certifications: list[str] | None = None,
    past_projects: list[dict[str, Any]] | None = None,
) -> None:
    """Shared mutator for both ORM Organization and InMemory test doubles."""
    if name is not None:
        target.name = name.strip()
    if business_categories is not None:
        target.business_categories = [c.strip().lower() for c in business_categories if c.strip()]
    if preferred_states is not None:
        target.preferred_states = [s.strip() for s in preferred_states if s.strip()]
    if annual_turnover_inr is not None:
        target.annual_turnover_inr = annual_turnover_inr
    if is_msme_registered is not None:
        target.is_msme_registered = is_msme_registered
    if max_emd_inr is not None:
        target.max_emd_inr = max_emd_inr
    if organization_tier is not None:
        target.organization_tier = organization_tier.strip().lower()
    if gst_number is not None:
        target.gst_number = gst_number.strip().upper() or None
    if pan_number is not None:
        target.pan_number = pan_number.strip().upper() or None
    if udyam_number is not None:
        target.udyam_number = udyam_number.strip().upper() or None
    if registered_address is not None:
        target.registered_address = registered_address.strip() or None
    if signatory_name is not None:
        target.signatory_name = signatory_name.strip() or None
    if signatory_designation is not None:
        target.signatory_designation = signatory_designation.strip() or None
    if contact_email is not None:
        target.contact_email = contact_email.strip() or None
    if contact_phone is not None:
        target.contact_phone = contact_phone.strip() or None
    if registered_city is not None:
        target.registered_city = registered_city.strip() or None
    if registered_state is not None:
        target.registered_state = registered_state.strip() or None
    if registered_postal_code is not None:
        target.registered_postal_code = registered_postal_code.strip() or None
    if registered_country is not None:
        target.registered_country = registered_country.strip().upper() or "IN"
    if website_url is not None:
        target.website_url = website_url.strip() or None
    if organization_size is not None:
        target.organization_size = organization_size.strip() or None
    if business_description is not None:
        target.business_description = business_description.strip() or None
    if certifications is not None:
        target.certifications = [c.strip() for c in certifications if c.strip()]
    if past_projects is not None:
        target.past_projects = list(past_projects)
    target.updated_at = datetime.now(UTC)


def _orm_to_org(org: Organization) -> OrganizationRecord:
    return OrganizationRecord(
        id=org.id,
        name=org.name,
        business_categories=list(org.business_categories or []),
        preferred_states=list(org.preferred_states or []),
        annual_turnover_inr=org.annual_turnover_inr,
        is_msme_registered=bool(org.is_msme_registered),
        max_emd_inr=org.max_emd_inr,
        organization_tier=org.organization_tier,
        gst_number=org.gst_number,
        pan_number=org.pan_number,
        udyam_number=org.udyam_number,
        registered_address=org.registered_address,
        signatory_name=org.signatory_name,
        signatory_designation=org.signatory_designation,
        contact_email=org.contact_email,
        contact_phone=org.contact_phone,
        registered_city=org.registered_city,
        registered_state=org.registered_state,
        registered_postal_code=org.registered_postal_code,
        registered_country=org.registered_country,
        website_url=org.website_url,
        organization_size=org.organization_size,
        business_description=org.business_description,
        primary_contact_user_id=org.primary_contact_user_id,
        profile_completed_at=org.profile_completed_at,
        certifications=list(org.certifications or []),
        past_projects=list(org.past_projects or []),
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


class SqlAlchemyOrgRepository:
    """SQLAlchemy 2.0 ORM repository for MSME and enterprise organization profiles."""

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
        organization_tier: str | None = None,
        gst_number: str | None = None,
        pan_number: str | None = None,
        udyam_number: str | None = None,
        registered_address: str | None = None,
        signatory_name: str | None = None,
        signatory_designation: str | None = None,
        contact_email: str | None = None,
        contact_phone: str | None = None,
        registered_city: str | None = None,
        registered_state: str | None = None,
        registered_postal_code: str | None = None,
        registered_country: str | None = None,
        website_url: str | None = None,
        organization_size: str | None = None,
        business_description: str | None = None,
        certifications: list[str] | None = None,
        past_projects: list[dict[str, Any]] | None = None,
    ) -> OrganizationRecord:
        org = self._session.scalars(
            select(Organization).where(Organization.id == organization_id).with_for_update()
        ).first()
        if not org:
            raise LookupError(f"Organization {organization_id} not found.")

        apply_org_profile_updates(
            org,
            name=name,
            business_categories=business_categories,
            preferred_states=preferred_states,
            annual_turnover_inr=annual_turnover_inr,
            is_msme_registered=is_msme_registered,
            max_emd_inr=max_emd_inr,
            organization_tier=organization_tier,
            gst_number=gst_number,
            pan_number=pan_number,
            udyam_number=udyam_number,
            registered_address=registered_address,
            signatory_name=signatory_name,
            signatory_designation=signatory_designation,
            contact_email=contact_email,
            contact_phone=contact_phone,
            registered_city=registered_city,
            registered_state=registered_state,
            registered_postal_code=registered_postal_code,
            registered_country=registered_country,
            website_url=website_url,
            organization_size=organization_size,
            business_description=business_description,
            certifications=certifications,
            past_projects=past_projects,
        )
        self._session.flush()
        self._session.refresh(org)
        return _orm_to_org(org)
