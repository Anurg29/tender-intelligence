from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.ask_ai.vector_repository import VectorChunkMatch
from app.shared.database.models import ProcurementRule


@dataclass(frozen=True, slots=True)
class PolicyRuleDef:
    rule_code: str
    title: str
    keywords: tuple[str, ...]
    explanation: str
    category: str = "GENERAL"
    source_version: str = "1.0"
    source_url: str | None = None


@dataclass(frozen=True, slots=True)
class MatchedComplianceRule:
    rule_code: str
    title: str
    applies: bool
    explanation: str
    source_version: str = "1.0"


_PROCUREMENT_LAWS: tuple[PolicyRuleDef, ...] = (
    PolicyRuleDef(
        rule_code="GFR-2017-R170",
        title="MSME / Udyam EMD Exemption (MSE Order 2012 & GFR Rule 170)",
        keywords=("emd", "earnest money", "msme", "mse", "udyam", "bid security", "exempt"),
        explanation=(
            "Under GFR 2017 Rule 170 and Public Procurement Policy for MSEs, Udyam-registered "
            "Micro & Small Enterprises are generally exempt from EMD submission unless excluded."
        ),
        category="MSME",
        source_version="GFR-2017",
        source_url="https://doe.gov.in/general-financial-rules",
    ),
    PolicyRuleDef(
        rule_code="GFR-2017-R171",
        title="Performance Security / PBG Requirement (GFR Rule 171)",
        keywords=("performance", "pbg", "security deposit", "bank guarantee"),
        explanation=(
            "Even where MSEs receive EMD waiver at bid stage, successful awardees must still "
            "furnish Performance Security Deposit (typically 3%-5% of contract value) per NIT."
        ),
        category="GFR",
        source_version="GFR-2017",
        source_url="https://doe.gov.in/general-financial-rules",
    ),
    PolicyRuleDef(
        rule_code="PP-MII-ORDER",
        title="Public Procurement (Preference to Make in India) Order",
        keywords=("make in india", "local content", "domestic", "class-i", "class i", "dpiit"),
        explanation=(
            "Class-I (>=50% local content) and Class-II (>=20%) local suppliers may claim "
            "purchase preference when specified in Central/State procurement notices."
        ),
        category="MII",
        source_version="MII-2020",
        source_url="https://dpiit.gov.in/public-procurement",
    ),
    PolicyRuleDef(
        rule_code="GFR-2017-R173-CORR",
        title="Corrigendum & Amendment Precedence",
        keywords=("corrigendum", "amendment", "extension", "revised", "updated"),
        explanation=(
            "Published corrigenda supersede original NIT clauses. Always verify you are "
            "quoting from the latest active DocumentVersion (is_current = true)."
        ),
        category="GFR",
        source_version="GFR-2017",
        source_url="https://doe.gov.in/general-financial-rules",
    ),
    PolicyRuleDef(
        rule_code="PROC-AFFIDAVIT-NB",
        title="Non-Blacklisting & Debarment Disclosure",
        keywords=("blacklist", "debar", "affidavit", "undertaking", "turnover", "audit"),
        explanation=(
            "Self-declaration of non-debarment and CA-certified annual turnover schedules are "
            "mandatory pre-qualification documents across Government eProcurement portals."
        ),
        category="GENERAL",
        source_version="GENERAL-1.0",
        source_url="https://eprocure.gov.in",
    ),
)


def load_active_procurement_rules(
    session: Session, *, as_of: date | None = None
) -> list[PolicyRuleDef]:
    """Load active, effective procurement rules from PostgreSQL."""
    target_date = as_of or date.today()
    stmt = (
        select(ProcurementRule)
        .where(
            ProcurementRule.is_active.is_(True),
            or_(
                ProcurementRule.effective_from.is_(None),
                ProcurementRule.effective_from <= target_date,
            ),
            or_(
                ProcurementRule.effective_to.is_(None),
                ProcurementRule.effective_to >= target_date,
            ),
        )
        .order_by(ProcurementRule.rule_code.asc())
    )
    rows = session.scalars(stmt).all()
    return [
        PolicyRuleDef(
            rule_code=row.rule_code,
            title=row.rule_title,
            keywords=tuple(str(k).lower() for k in (row.keywords or [])),
            explanation=row.rule_text,
            category=row.category,
            source_version=row.source_version,
            source_url=row.source_url,
        )
        for row in rows
    ]


def match_applicable_rules(
    *,
    question: str,
    hits: list[VectorChunkMatch],
    rules_override: Sequence[PolicyRuleDef] | None = None,
) -> list[MatchedComplianceRule]:
    """Attach deterministic Indian procurement laws & MSME rules grounded in query + hits."""
    rules_source: Sequence[PolicyRuleDef] = (
        rules_override if rules_override else _PROCUREMENT_LAWS
    )
    combined = (question + " " + " ".join(h.content for h in hits)).lower()
    matched: list[MatchedComplianceRule] = []
    for rule in rules_source:
        if any(kw in combined for kw in rule.keywords):
            matched.append(
                MatchedComplianceRule(
                    rule_code=rule.rule_code,
                    title=rule.title,
                    applies=True,
                    explanation=rule.explanation,
                    source_version=rule.source_version,
                )
            )
    return matched[:3]
