from dataclasses import dataclass

from app.modules.ask_ai.vector_repository import VectorChunkMatch


@dataclass(frozen=True, slots=True)
class PolicyRuleDef:
    rule_code: str
    title: str
    keywords: tuple[str, ...]
    explanation: str


@dataclass(frozen=True, slots=True)
class MatchedComplianceRule:
    rule_code: str
    title: str
    applies: bool
    explanation: str


_PROCUREMENT_LAWS: tuple[PolicyRuleDef, ...] = (
    PolicyRuleDef(
        rule_code="GFR-2017-R170",
        title="MSME / Udyam EMD Exemption (MSE Order 2012 & GFR Rule 170)",
        keywords=("emd", "earnest money", "msme", "mse", "udyam", "bid security", "exempt"),
        explanation=(
            "Under GFR 2017 Rule 170 and Public Procurement Policy for MSEs, Udyam-registered "
            "Micro & Small Enterprises are generally exempt from EMD submission unless excluded."
        ),
    ),
    PolicyRuleDef(
        rule_code="GFR-2017-R171",
        title="Performance Security / PBG Requirement (GFR Rule 171)",
        keywords=("performance", "pbg", "security deposit", "bank guarantee"),
        explanation=(
            "Even where MSEs receive EMD waiver at bid stage, successful awardees must still "
            "furnish Performance Security Deposit (typically 3%-5% of contract value) per NIT."
        ),
    ),
    PolicyRuleDef(
        rule_code="PP-MII-ORDER",
        title="Public Procurement (Preference to Make in India) Order",
        keywords=("make in india", "local content", "domestic", "class-i", "class i", "dpiit"),
        explanation=(
            "Class-I (>=50% local content) and Class-II (>=20%) local suppliers may claim "
            "purchase preference when specified in Central/State procurement notices."
        ),
    ),
    PolicyRuleDef(
        rule_code="GFR-2017-R173-CORR",
        title="Corrigendum & Amendment Precedence",
        keywords=("corrigendum", "amendment", "extension", "revised", "updated"),
        explanation=(
            "Published corrigenda supersede original NIT clauses. Always verify you are "
            "quoting from the latest active DocumentVersion (is_current = true)."
        ),
    ),
    PolicyRuleDef(
        rule_code="PROC-AFFIDAVIT-NB",
        title="Non-Blacklisting & Debarment Disclosure",
        keywords=("blacklist", "debar", "affidavit", "undertaking", "turnover", "audit"),
        explanation=(
            "Self-declaration of non-debarment and CA-certified annual turnover schedules are "
            "mandatory pre-qualification documents across Government eProcurement portals."
        ),
    ),
)


def match_applicable_rules(
    *, question: str, hits: list[VectorChunkMatch]
) -> list[MatchedComplianceRule]:
    """Attach deterministic Indian procurement laws & MSME rules grounded in query + hits."""
    combined = (question + " " + " ".join(h.content for h in hits)).lower()
    matched: list[MatchedComplianceRule] = []
    for rule in _PROCUREMENT_LAWS:
        if any(kw in combined for kw in rule.keywords):
            matched.append(
                MatchedComplianceRule(
                    rule_code=rule.rule_code,
                    title=rule.title,
                    applies=True,
                    explanation=rule.explanation,
                )
            )
    return matched[:3]
