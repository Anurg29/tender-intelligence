from dataclasses import dataclass
from typing import Any

from app.domain.models import OrganizationRecord, TenderRecord


@dataclass(frozen=True, slots=True)
class ChecklistRule:
    doc_code: str
    doc_name: str
    category: str
    keywords: tuple[str, ...]
    tiers: tuple[str, ...]
    vault_field: str | None
    mandatory_by_default: bool


_CHECKLIST_RULES: tuple[ChecklistRule, ...] = (
    ChecklistRule(
        doc_code="gst_certificate",
        doc_name="GST Registration Certificate (GSTIN)",
        category="tax-compliance",
        keywords=("gst", "gstin", "goods and services tax"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="gst_number",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="pan_card",
        doc_name="Permanent Account Number (PAN) Copy",
        category="tax-compliance",
        keywords=("pan card", "permanent account number", "pan copy"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="pan_number",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="udyam_msme_cert",
        doc_name="Udyam / MSME Registration Certificate",
        category="msme-benefit",
        keywords=("udyam", "msme", "mse registration", "ssi certificate"),
        tiers=("msme",),
        vault_field="udyam_number",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="emd_bid_security",
        doc_name="Earnest Money Deposit (EMD) / Bid Security or Exemption Proof",
        category="financial",
        keywords=("emd", "earnest money", "bid security", "bank guarantee"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="max_emd_inr",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="ca_turnover_cert",
        doc_name="CA-Certified Annual Turnover & Audited Balance Sheet",
        category="financial",
        keywords=("turnover", "balance sheet", "audited", "ca certificate", "net worth"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="annual_turnover_inr",
        mandatory_by_default=False,
    ),
    ChecklistRule(
        doc_code="past_work_orders",
        doc_name="Past Work Orders & Completion Certificates",
        category="experience",
        keywords=("work order", "similar work", "completion certificate", "experience"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="past_projects",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="board_resolution_poa",
        doc_name="Board Resolution / Power of Attorney / Partnership Deed",
        category="legal-governance",
        keywords=("board resolution", "power of attorney", "partnership deed", "authorization"),
        tiers=("partnership", "enterprise"),
        vault_field="signatory_name",
        mandatory_by_default=True,
    ),
    ChecklistRule(
        doc_code="iso_quality_certs",
        doc_name="ISO / Technical & Quality Accreditations",
        category="technical",
        keywords=("iso ", "bis ", "quality certificate", "calibration", "accreditation"),
        tiers=("partnership", "enterprise"),
        vault_field="certifications",
        mandatory_by_default=False,
    ),
    ChecklistRule(
        doc_code="non_blacklisting_affidavit",
        doc_name="Non-Blacklisting & Unconditional Bid Acceptance Undertaking",
        category="declaration",
        keywords=("blacklisting", "debarment", "undertaking", "affidavit"),
        tiers=("msme", "partnership", "enterprise"),
        vault_field="__auto__",
        mandatory_by_default=True,
    ),
)


def _match_chunk_evidence(
    keywords: tuple[str, ...], chunks: list[dict[str, Any]]
) -> tuple[bool, int | None, str | None]:
    for chunk in chunks:
        text = str(chunk.get("content", ""))
        text_l = text.lower()
        if any(kw in text_l for kw in keywords):
            page = int(chunk.get("page_number", 1))
            return True, page, text[:220]
    return False, None, None


def _vault_status(
    *,
    rule: ChecklistRule,
    org: OrganizationRecord,
    tender: TenderRecord,
) -> tuple[str, str]:
    if rule.doc_code == "emd_bid_security" and org.is_msme_registered and tender.is_msme_exempt:
        return "exempt_msme", "Waived via Udyam/MSME EMD exemption detected on this tender."

    if rule.vault_field == "__auto__":
        return "auto_generated", "Auto-generated in your Bid Packet ready for signature."

    if not rule.vault_field:
        return "missing", "Upload or verify before submission."

    val = getattr(org, rule.vault_field, None)
    if val:
        return "ready", f"Available from Company Vault ({rule.vault_field})."
    return "missing", f"Missing in Company Vault ({rule.vault_field}); update profile or attach."


def extract_required_documents_from_chunks(
    *,
    tender: TenderRecord,
    org: OrganizationRecord,
    chunks: list[dict[str, Any]],
    tier_override: str | None = None,
) -> list[dict[str, Any]]:
    """Extract required tender documents from indexed chunks + entity tier rules."""
    tier = (tier_override or org.organization_tier or "msme").strip().lower()
    synthetic_chunk = {
        "page_number": 1,
        "content": f"{tender.title} category={tender.category} msme_exempt={tender.is_msme_exempt}",
    }
    search_pool = chunks or [synthetic_chunk]

    checklist: list[dict[str, Any]] = []
    for rule in _CHECKLIST_RULES:
        found, page_num, snippet = _match_chunk_evidence(rule.keywords, search_pool)
        applies_to_tier = tier in rule.tiers
        if not found and not (rule.mandatory_by_default and applies_to_tier):
            continue

        status, action_hint = _vault_status(rule=rule, org=org, tender=tender)
        checklist.append(
            {
                "doc_code": rule.doc_code,
                "doc_name": rule.doc_name,
                "category": rule.category,
                "mandatory": rule.mandatory_by_default or found,
                "status": status,
                "citation_page": page_num,
                "evidence_snippet": snippet,
                "action_hint": action_hint,
            }
        )
    return checklist


def _fmt_inr(amount: int | None) -> str:
    if amount is None:
        return "Not specified"
    return f"INR {amount:,}"


def build_bid_packet_sections(
    *,
    tender: TenderRecord,
    org: OrganizationRecord,
    required_documents: list[dict[str, Any]],
    tier_override: str | None = None,
    custom_notes: str | None = None,
) -> tuple[dict[str, Any], int]:
    """Generate resume-maker style structured bid sections tailored for MSME or Enterprise."""
    tier = (tier_override or org.organization_tier or "msme").strip().lower()
    authority = tender.issuing_authority or "The Procurement Officer / Tender Inviting Authority"
    signatory = org.signatory_name or "Authorized Signatory"
    designation = org.signatory_designation or (
        "Proprietor / MSME Owner" if tier == "msme" else "Director / Authorized Representative"
    )

    ready_states = {"ready", "exempt_msme", "auto_generated"}
    ready_count = sum(1 for item in required_documents if item.get("status") in ready_states)
    score = int(round((ready_count / len(required_documents)) * 100)) if required_documents else 100

    cover_letter = (
        f"To,\n{authority}\n\n"
        f"Subject: Bid Submission for '{tender.title}' (Ref: {tender.reference_number})\n\n"
        f"Respected Sir/Madam,\n\n"
        f"We, {org.name} (Entity Track: {tier.upper()}), hereby submit our technical and "
        f"commercial bid in response to Tender Reference {tender.reference_number} for "
        f"'{tender.title}'.\n"
        f"Our firm meets the eligibility requirements with GSTIN: {org.gst_number or 'Pending'}, "
        f"PAN: {org.pan_number or 'Pending'}, and Udyam/MSME: "
        f"{org.udyam_number or ('Applicable - Pending' if org.is_msme_registered else 'N/A')}.\n"
        f"Kindly find enclosed our capability resume, compliance declarations, and supporting "
        f"schedules.\n\n"
        f"Sincerely,\n{signatory}\n{designation}\n{org.name}\n"
        f"{org.registered_address or ''}"
    ).strip()

    if org.is_msme_registered and tender.is_msme_exempt:
        emd_declaration = (
            f"MSME / UDYAM EMD EXEMPTION DECLARATION\n"
            f"We confirm that {org.name} is a registered Micro/Small Enterprise under Udyam "
            f"Registration No. {org.udyam_number or '[ENTER UDYAM NO.]'} and is eligible for "
            f"100% Earnest Money Deposit (EMD) exemption under Public Procurement Policy "
            f"(Tender EMD: {_fmt_inr(tender.emd_amount_inr)} waived)."
        )
    else:
        emd_declaration = (
            f"EMD / BID SECURITY COVERING STATEMENT\n"
            f"{org.name} undertakes to furnish the applicable Bid Security / EMD of "
            f"{_fmt_inr(tender.emd_amount_inr)} via online e-payment / Demand Draft / Bank "
            f"Guarantee in favor of {authority} prior to bid closing."
        )

    cert_text = ", ".join(org.certifications) if org.certifications else "Standard Compliance"
    cat_text = ", ".join(org.business_categories) if org.business_categories else tender.category
    state_text = ", ".join(org.preferred_states) if org.preferred_states else "Pan-India"

    capability_summary = {
        "organization_name": org.name,
        "organization_tier": tier,
        "gst_number": org.gst_number or "Pending",
        "pan_number": org.pan_number or "Pending",
        "udyam_number": org.udyam_number or "N/A",
        "annual_turnover_inr": _fmt_inr(org.annual_turnover_inr),
        "core_sectors": cat_text,
        "service_regions": state_text,
        "certifications": cert_text,
        "contact": f"{org.contact_email or ''} | {org.contact_phone or ''}".strip(" |"),
        "address": org.registered_address or "Pending",
    }

    if tier == "enterprise":
        undertaking_extra = (
            "Attached Authorized Signatory / Board Resolution reference: "
            f"{signatory} ({designation}) is duly authorized to bind {org.name}."
        )
    else:
        undertaking_extra = (
            f"Executed on behalf of MSME/Firm {org.name} by {signatory} ({designation})."
        )

    undertaking = (
        f"SELF-DECLARATION OF NON-BLACKLISTING & TENDER COMPLIANCE\n"
        f"I, {signatory} ({designation}), on behalf of {org.name}, solemnly affirm that our "
        f"organization has not been blacklisted or debarred by any Central/State Government "
        f"department or PSU as of the bid submission date, and we unconditionally accept all "
        f"terms of Tender Ref {tender.reference_number}. {undertaking_extra}"
    )

    sections: dict[str, Any] = {
        "cover_letter": cover_letter,
        "emd_or_exemption_declaration": emd_declaration,
        "company_capability_profile": capability_summary,
        "past_projects_schedule": list(org.past_projects or []),
        "non_blacklisting_undertaking": undertaking,
        "custom_notes": custom_notes or "",
    }
    return sections, score
