from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.domain.models import CompanyCertificateRecord, OrganizationRecord, TenderRecord


@dataclass(frozen=True, slots=True)
class EligibilityCheckItem:
    code: str
    label: str
    status: Literal["matched", "warning", "missing"]
    detail: str
    weight: int
    result_label: Literal["pass", "fail", "unknown", "review"] = "unknown"
    clause_ref: str | None = None
    page_number: int | None = None
    required_value: str | None = None
    company_certificate_summary: str | None = None
    certificate_id: UUID | None = None
    verification_status: str | None = None
    next_action: Literal[
        "view_certificate", "add_certificate", "review_certificate", "complete_profile"
    ] | None = None


@dataclass(frozen=True, slots=True)
class EligibilityReport:
    overall_score: int
    eligible: bool
    summary: str
    checks: list[EligibilityCheckItem]


def _pick_certificate(
    certificates: Sequence[CompanyCertificateRecord], *certificate_types: str
) -> CompanyCertificateRecord | None:
    wanted = set(certificate_types)
    matching = [c for c in certificates if c.certificate_type in wanted]
    for status in ("verified", "pending_review", "rejected"):
        for cert in matching:
            if cert.verification_status == status:
                return cert
    return None


def _fmt_lakhs_or_inr(val: int) -> str:
    if val >= 10_000_000:
        return f"₹{val / 10_000_000:.2f} Cr"
    if val >= 100_000:
        return f"₹{val / 100_000:.2f} Lakh"
    return f"INR {val:,}"


def evaluate_tender_eligibility(
    *,
    tender: TenderRecord,
    org: OrganizationRecord,
    certificates: Sequence[CompanyCertificateRecord] = (),
    extracted_min_turnover_inr: int | None = None,
) -> EligibilityReport:
    """Compare tender financial/category criteria against Organization Vault + Certificates."""
    checks: list[EligibilityCheckItem] = []

    # 1. Annual turnover vs extracted RFP minimum (or 30% of estimated cost benchmark)
    req_turnover = (
        extracted_min_turnover_inr
        if extracted_min_turnover_inr is not None
        else (int(tender.estimated_value_inr * 0.3) if tender.estimated_value_inr else None)
    )
    req_turnover_txt = (
        f"At least {_fmt_lakhs_or_inr(req_turnover)}" if req_turnover else "Not specified"
    )
    turnover_cert = _pick_certificate(certificates, "turnover_cert")
    if org.annual_turnover_inr is None:
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="warning",
                detail="Add annual turnover in Company Vault to verify eligibility.",
                weight=25,
                result_label="unknown",
                clause_ref="Financial Eligibility",
                required_value=req_turnover_txt,
                company_certificate_summary="No turnover declared",
                certificate_id=turnover_cert.id if turnover_cert else None,
                verification_status=turnover_cert.verification_status if turnover_cert else None,
                next_action="complete_profile",
            )
        )
    elif req_turnover is None or org.annual_turnover_inr >= req_turnover:
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="matched",
                detail=(
                    f"Vault turnover {_fmt_lakhs_or_inr(org.annual_turnover_inr)} "
                    "satisfies requirement."
                ),
                weight=25,
                result_label="pass",
                clause_ref="Financial Eligibility",
                required_value=req_turnover_txt,
                company_certificate_summary=(
                    f"{_fmt_lakhs_or_inr(org.annual_turnover_inr)} declared"
                ),
                certificate_id=turnover_cert.id if turnover_cert else None,
                verification_status=turnover_cert.verification_status if turnover_cert else None,
                next_action="view_certificate" if turnover_cert else "add_certificate",
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="missing",
                detail=(
                    f"Vault {_fmt_lakhs_or_inr(org.annual_turnover_inr)} is below required "
                    f"{_fmt_lakhs_or_inr(req_turnover)}."
                ),
                weight=25,
                result_label="fail",
                clause_ref="Financial Eligibility",
                required_value=req_turnover_txt,
                company_certificate_summary=(
                    f"{_fmt_lakhs_or_inr(org.annual_turnover_inr)} declared"
                ),
                certificate_id=turnover_cert.id if turnover_cert else None,
                verification_status=turnover_cert.verification_status if turnover_cert else None,
                next_action="complete_profile",
            )
        )

    # 2. EMD / MSME exemption
    udyam_cert = _pick_certificate(certificates, "udyam_cert")
    if org.is_msme_registered and tender.is_msme_exempt:
        checks.append(
            EligibilityCheckItem(
                code="emd_msme",
                label="EMD / MSME Exemption",
                status="matched",
                detail="100% EMD exemption applies via Udyam/MSME registration.",
                weight=25,
                result_label="pass",
                clause_ref="GFR Rule 170 / EMD",
                required_value=(
                    _fmt_lakhs_or_inr(tender.emd_amount_inr) if tender.emd_amount_inr else "Exempt"
                ),
                company_certificate_summary=org.udyam_number or "MSME Registered",
                certificate_id=udyam_cert.id if udyam_cert else None,
                verification_status=udyam_cert.verification_status if udyam_cert else None,
                next_action="view_certificate" if udyam_cert else None,
            )
        )
    elif tender.emd_amount_inr is None or (
        org.max_emd_inr is not None and tender.emd_amount_inr <= org.max_emd_inr
    ):
        emd_txt = (
            f"{_fmt_lakhs_or_inr(tender.emd_amount_inr)} within your EMD limit"
            if tender.emd_amount_inr is not None
            else "No blocking EMD amount listed"
        )
        checks.append(
            EligibilityCheckItem(
                code="emd_msme",
                label="EMD / Bid Security",
                status="matched",
                detail=emd_txt,
                weight=25,
                result_label="pass",
                clause_ref="Bid Security / EMD",
                required_value=(
                    _fmt_lakhs_or_inr(tender.emd_amount_inr)
                    if tender.emd_amount_inr
                    else "Not specified"
                ),
                company_certificate_summary=(
                    f"Limit {_fmt_lakhs_or_inr(org.max_emd_inr)}" if org.max_emd_inr else "Ready"
                ),
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="emd_msme",
                label="EMD / Bid Security",
                status="warning",
                detail=(
                    f"Tender EMD {_fmt_lakhs_or_inr(tender.emd_amount_inr)} exceeds vault limit."
                ),
                weight=25,
                result_label="review",
                clause_ref="Bid Security / EMD",
                required_value=_fmt_lakhs_or_inr(tender.emd_amount_inr),
                company_certificate_summary=(
                    f"Vault max {_fmt_lakhs_or_inr(org.max_emd_inr)}"
                    if org.max_emd_inr is not None
                    else "No EMD limit set"
                ),
                next_action="complete_profile",
            )
        )

    # 3. Business sector & similar work orders
    work_cert = _pick_certificate(certificates, "work_order")
    if not org.business_categories or tender.category in org.business_categories:
        checks.append(
            EligibilityCheckItem(
                code="category",
                label="Sector & Similar Work Scope",
                status="matched",
                detail=f"Tender sector '{tender.category}' aligns with your profile.",
                weight=20,
                result_label="pass",
                clause_ref="Technical Experience",
                required_value=tender.category,
                company_certificate_summary=(
                    f"{len(org.past_projects)} project(s)"
                    + (f" + {work_cert.file_name}" if work_cert else "")
                ),
                certificate_id=work_cert.id if work_cert else None,
                verification_status=work_cert.verification_status if work_cert else None,
                next_action="view_certificate" if work_cert else None,
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="category",
                label="Sector & Similar Work Scope",
                status="warning",
                detail=f"Sector '{tender.category}' is outside preferred profile categories.",
                weight=20,
                result_label="review",
                clause_ref="Technical Experience",
                required_value=tender.category,
                company_certificate_summary=", ".join(org.business_categories),
                certificate_id=work_cert.id if work_cert else None,
                verification_status=work_cert.verification_status if work_cert else None,
                next_action="complete_profile",
            )
        )

    # 4. Tax Registration & Linked Company Certificates
    reg_cert = _pick_certificate(certificates, "contractor_registration", "gst_cert", "pan_card")
    has_ids = bool(org.gst_number and org.pan_number)
    has_exp = bool(org.past_projects)
    if reg_cert and reg_cert.verification_status == "rejected":
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Registration & Statutory Certificates",
                status="missing",
                detail=(
                    f"Certificate '{reg_cert.certificate_title}' was rejected; upload a valid file."
                ),
                weight=30,
                result_label="fail",
                clause_ref="Contractor Registration",
                required_value="Valid registration & GST/PAN",
                company_certificate_summary=f"Rejected: {reg_cert.file_name}",
                certificate_id=reg_cert.id,
                verification_status=reg_cert.verification_status,
                next_action="add_certificate",
            )
        )
    elif reg_cert and reg_cert.verification_status == "pending_review":
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Registration & Statutory Certificates",
                status="warning",
                detail=(
                    f"Certificate '{reg_cert.certificate_title}' is pending review before Pass."
                ),
                weight=30,
                result_label="unknown",
                clause_ref="Contractor Registration",
                required_value="Valid registration & GST/PAN",
                company_certificate_summary=f"Pending review: {reg_cert.file_name}",
                certificate_id=reg_cert.id,
                verification_status=reg_cert.verification_status,
                next_action="review_certificate",
            )
        )
    elif has_ids and has_exp:
        summary_txt = f"GST/PAN verified with {len(org.past_projects)} past project(s) on file."
        if reg_cert:
            summary_txt += f" Certificate linked: {reg_cert.file_name}."
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Tax Registration & Past Experience",
                status="matched",
                detail=summary_txt,
                weight=30,
                result_label="pass",
                clause_ref="Contractor Registration",
                required_value="Valid GST, PAN & Work History",
                company_certificate_summary=(
                    reg_cert.file_name if reg_cert else "GST/PAN + Past Projects"
                ),
                certificate_id=reg_cert.id if reg_cert else None,
                verification_status=reg_cert.verification_status if reg_cert else None,
                next_action="view_certificate" if reg_cert else "add_certificate",
            )
        )
    elif has_ids or has_exp or reg_cert:
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Tax Registration & Past Experience",
                status="warning",
                detail=(
                    "Complete both GST/PAN and past work orders or link a registration certificate."
                ),
                weight=30,
                result_label="unknown",
                clause_ref="Contractor Registration",
                required_value="Valid GST, PAN & Registration Certificate",
                company_certificate_summary=(
                    reg_cert.file_name if reg_cert else "No certificate file linked"
                ),
                certificate_id=reg_cert.id if reg_cert else None,
                verification_status=reg_cert.verification_status if reg_cert else None,
                next_action="add_certificate",
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Tax Registration & Past Experience",
                status="missing",
                detail="Missing GSTIN, PAN, and past work orders in Company Vault.",
                weight=30,
                result_label="fail",
                clause_ref="Contractor Registration",
                required_value="GSTIN, PAN & Work Orders",
                company_certificate_summary="No certificate linked",
                next_action="add_certificate",
            )
        )

    earned = 0
    total_weight = sum(c.weight for c in checks)
    for c in checks:
        if c.status == "matched":
            earned += c.weight
        elif c.status == "warning":
            earned += int(c.weight * 0.5)

    overall_score = int(round((earned / total_weight) * 100)) if total_weight else 100
    has_blocking = any(c.status == "missing" or c.result_label == "unknown" for c in checks)
    eligible = overall_score >= 70 and not has_blocking
    summary = (
        "Based on your Company Vault and linked certificates, your organization passes all "
        "mandatory rules."
        if eligible
        else "Resolve unknown or missing certificates/criteria below before finalizing your Bid."
    )
    return EligibilityReport(
        overall_score=overall_score,
        eligible=eligible,
        summary=summary,
        checks=checks,
    )
