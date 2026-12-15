from dataclasses import dataclass
from typing import Literal

from app.domain.models import OrganizationRecord, TenderRecord


@dataclass(frozen=True, slots=True)
class EligibilityCheckItem:
    code: str
    label: str
    status: Literal["matched", "warning", "missing"]
    detail: str
    weight: int


@dataclass(frozen=True, slots=True)
class EligibilityReport:
    overall_score: int
    eligible: bool
    summary: str
    checks: list[EligibilityCheckItem]


def evaluate_tender_eligibility(
    *, tender: TenderRecord, org: OrganizationRecord
) -> EligibilityReport:
    """Compare tender financial/category criteria against Organization Company Vault."""
    checks: list[EligibilityCheckItem] = []

    # 1. Annual turnover vs estimated value (or 30% minimum rule if unspecified)
    req_turnover = tender.estimated_value_inr
    if org.annual_turnover_inr is None:
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="warning",
                detail="Add annual turnover in Company Vault to verify eligibility.",
                weight=25,
            )
        )
    elif req_turnover is None or org.annual_turnover_inr >= int(req_turnover * 0.3):
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="matched",
                detail=f"Vault turnover INR {org.annual_turnover_inr:,} satisfies benchmark.",
                weight=25,
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="turnover",
                label="Annual Turnover Requirement",
                status="missing",
                detail=(
                    f"Vault INR {org.annual_turnover_inr:,} below 30% of "
                    f"estimated INR {req_turnover:,}."
                ),
                weight=25,
            )
        )

    # 2. EMD / MSME exemption
    if org.is_msme_registered and tender.is_msme_exempt:
        checks.append(
            EligibilityCheckItem(
                code="emd_msme",
                label="EMD / MSME Exemption",
                status="matched",
                detail="100% EMD exemption applies via Udyam/MSME registration.",
                weight=25,
            )
        )
    elif tender.emd_amount_inr is None or (
        org.max_emd_inr is not None and tender.emd_amount_inr <= org.max_emd_inr
    ):
        emd_txt = (
            f"INR {tender.emd_amount_inr:,} within your EMD limit"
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
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="emd_msme",
                label="EMD / Bid Security",
                status="warning",
                detail=f"Tender EMD INR {tender.emd_amount_inr:,} exceeds vault max limit.",
                weight=25,
            )
        )

    # 3. Business sector / category match
    if not org.business_categories or tender.category in org.business_categories:
        checks.append(
            EligibilityCheckItem(
                code="category",
                label="Sector & Work Scope",
                status="matched",
                detail=f"Tender sector '{tender.category}' aligns with your profile.",
                weight=20,
            )
        )
    else:
        checks.append(
            EligibilityCheckItem(
                code="category",
                label="Sector & Work Scope",
                status="warning",
                detail=f"Sector '{tender.category}' is outside preferred profile categories.",
                weight=20,
            )
        )

    # 4. Past Experience & Credentials (GST / PAN / Work Orders)
    has_ids = bool(org.gst_number and org.pan_number)
    has_exp = bool(org.past_projects)
    if has_ids and has_exp:
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Tax Registration & Past Experience",
                status="matched",
                detail=(
                    f"GST/PAN verified with {len(org.past_projects)} past project(s) on file."
                ),
                weight=30,
            )
        )
    elif has_ids or has_exp:
        checks.append(
            EligibilityCheckItem(
                code="credentials",
                label="Tax Registration & Past Experience",
                status="warning",
                detail="Complete both GST/PAN and past work orders in Company Vault.",
                weight=30,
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
    eligible = overall_score >= 70 and not any(c.status == "missing" for c in checks)
    summary = (
        "Based on your Company Vault, your organization meets the primary requirements."
        if eligible
        else "Review highlighted gaps in your Company Vault before submitting a bid."
    )
    return EligibilityReport(
        overall_score=overall_score,
        eligible=eligible,
        summary=summary,
        checks=checks,
    )
