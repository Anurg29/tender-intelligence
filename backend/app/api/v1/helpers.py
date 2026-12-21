from collections.abc import Sequence

from app.domain.models import CompanyCertificateRecord, OrganizationRecord, TenderRecord
from app.modules.alerts.schemas import EligibilityCheckOut, TenderEligibilityOut
from app.modules.eligibility.service import evaluate_tender_eligibility
from app.modules.tenders.schemas import TenderOut


def to_tender_out(record: TenderRecord) -> TenderOut:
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


def build_eligibility_out(
    *,
    tender: TenderRecord,
    org: OrganizationRecord,
    certificates: Sequence[CompanyCertificateRecord] = (),
    extracted_min_turnover_inr: int | None = None,
    recheck_required: bool = False,
    based_on_documents: list[str] | None = None,
) -> TenderEligibilityOut:
    report = evaluate_tender_eligibility(
        tender=tender,
        org=org,
        certificates=certificates,
        extracted_min_turnover_inr=extracted_min_turnover_inr,
    )
    return TenderEligibilityOut(
        tender_id=tender.id,
        organization_tier=org.organization_tier,
        overall_score=report.overall_score,
        eligible=report.eligible,
        summary=report.summary,
        recheck_required=recheck_required,
        based_on_documents=list(based_on_documents or []),
        checks=[
            EligibilityCheckOut(
                code=c.code,
                label=c.label,
                status=c.status,
                detail=c.detail,
                weight=c.weight,
                result_label=c.result_label,
                clause_ref=c.clause_ref,
                page_number=c.page_number,
                required_value=c.required_value,
                company_certificate_summary=c.company_certificate_summary,
                certificate_id=c.certificate_id,
                verification_status=c.verification_status,
                next_action=c.next_action,
            )
            for c in report.checks
        ],
    )
