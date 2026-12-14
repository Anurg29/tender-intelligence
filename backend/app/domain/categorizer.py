import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CategorySeed:
    slug: str
    display_name: str
    description: str
    keywords: tuple[str, ...]
    sort_order: int


DEFAULT_CATEGORY_SEEDS: tuple[CategorySeed, ...] = (
    CategorySeed(
        slug="civil-construction",
        display_name="Civil & Road Construction",
        description="Roads, highways, bridges, culverts, buildings, drainage, and civil works.",
        keywords=(
            "road",
            "highway",
            "bridge",
            "culvert",
            "bituminous",
            "asphalt",
            "cement concrete",
            "resurfacing",
            "widening",
            "building",
            "civil work",
            "construction",
            "drainage",
            "pavement",
        ),
        sort_order=10,
    ),
    CategorySeed(
        slug="it-software",
        display_name="IT, Software & Cloud",
        description="Software, cloud, OCR, servers, laptops, websites, CCTV, and IT systems.",
        keywords=(
            "software",
            "cloud",
            "ocr",
            "archival",
            "server",
            "laptop",
            "computer",
            "website",
            "portal",
            "network",
            "cctv",
            "cybersecurity",
            "digitization",
            "ai ",
            "erp",
        ),
        sort_order=20,
    ),
    CategorySeed(
        slug="electrical-solar",
        display_name="Electrical & Solar Energy",
        description="Solar rooftop/streetlights, transformers, wiring, substations, and UPS.",
        keywords=(
            "solar",
            "transformer",
            "street light",
            "led light",
            "electrical",
            "wiring",
            "substation",
            "generator",
            "inverter",
            "ups ",
            "cable",
        ),
        sort_order=30,
    ),
    CategorySeed(
        slug="housekeeping-manpower",
        display_name="Housekeeping & Manpower Supply",
        description="Cleaning, sanitation, outsourced manpower, operators, and gardening.",
        keywords=(
            "housekeeping",
            "cleaning",
            "sanitation",
            "sweeping",
            "manpower",
            "outsourcing",
            "data entry operator",
            "gardener",
        ),
        sort_order=40,
    ),
    CategorySeed(
        slug="medical-healthcare",
        display_name="Medical, Pharma & Healthcare",
        description="Hospital supplies, medicines, diagnostics, surgical items, and lab reagents.",
        keywords=(
            "medical",
            "hospital",
            "medicine",
            "surgical",
            "diagnostic",
            "pharma",
            "healthcare",
            "laboratory",
            "reagent",
            "x-ray",
        ),
        sort_order=50,
    ),
    CategorySeed(
        slug="office-supplies",
        display_name="Office Stationery & Furniture",
        description="Stationery, office chairs, printers, toners, photocopiers, and A4 paper.",
        keywords=(
            "stationery",
            "furniture",
            "printer",
            "toner",
            "photocopier",
            "a4 paper",
            "printing",
            "office chair",
        ),
        sort_order=60,
    ),
    CategorySeed(
        slug="transport-logistics",
        display_name="Transport, Vehicles & Logistics",
        description="Vehicle hiring, freight, courier, bus hiring, and ambulance transport.",
        keywords=(
            "vehicle hiring",
            "transport",
            "logistics",
            "courier",
            "freight",
            "bus hiring",
            "ambulance",
            "taxi",
        ),
        sort_order=70,
    ),
    CategorySeed(
        slug="security-services",
        display_name="Security & Fire Safety Services",
        description="Security guards, watchmen, fire safety systems, and surveillance.",
        keywords=(
            "security guard",
            "security service",
            "watchman",
            "fire safety",
            "fire extinguisher",
            "surveillance",
        ),
        sort_order=80,
    ),
    CategorySeed(
        slug="catering-hospitality",
        display_name="Catering, Canteen & Hospitality",
        description="Canteen operations, mess services, food supply, and catering.",
        keywords=(
            "catering",
            "canteen",
            "mess service",
            "food supply",
            "hospitality",
            "tiffin",
        ),
        sort_order=90,
    ),
    CategorySeed(
        slug="amc-maintenance",
        display_name="AMC, Repair & Maintenance",
        description="Annual maintenance contracts, servicing, repair, and calibration.",
        keywords=(
            "annual maintenance",
            "amc",
            "repair and maintenance",
            "servicing",
            "calibration",
        ),
        sort_order=100,
    ),
    CategorySeed(
        slug="general",
        display_name="General & Miscellaneous",
        description="Uncategorized or multi-sector tenders.",
        keywords=(),
        sort_order=999,
    ),
)

DEFAULT_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    seed.slug: seed.keywords for seed in DEFAULT_CATEGORY_SEEDS if seed.keywords
}

_MSME_EXEMPT_RE = re.compile(
    r"(msme|mse|udyam|startup).{0,45}(exempt|exemption|waiv|relax)"
    r"|(exempt|exemption|waiv).{0,45}(msme|mse|udyam|emd)",
    re.IGNORECASE | re.DOTALL,
)

_INR_UNIT_MULTIPLIER: dict[str, int] = {
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
}

_EMD_AMOUNT_RE = re.compile(
    r"(?:emd|earnest\s+money(?:\s+deposit)?)\D{0,35}?"
    r"(?:inr|rs\.?|₹)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(lakhs?|lacs?|crores?|cr)?",
    re.IGNORECASE,
)

_EST_VALUE_RE = re.compile(
    r"(?:estimated\s+(?:cost|value)|tender\s+value|project\s+cost)\D{0,35}?"
    r"(?:inr|rs\.?|₹)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(lakhs?|lacs?|crores?|cr)?",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class MsmeSignals:
    is_msme_exempt: bool
    emd_amount_inr: int | None
    estimated_value_inr: int | None


def _parse_inr_amount(raw_num: str, unit: str | None) -> int | None:
    cleaned = raw_num.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    multiplier = _INR_UNIT_MULTIPLIER.get((unit or "").lower().strip(), 1)
    return int(round(value * multiplier))


def classify_tender_category(
    title: str,
    body_text: str = "",
    category_keywords: Mapping[str, Sequence[str]] | None = None,
) -> str:
    """Classify a tender using DB-backed category_master keywords (with default fallback)."""
    rules = category_keywords if category_keywords is not None else DEFAULT_CATEGORY_KEYWORDS
    title_l = title.lower()
    body_l = body_text.lower()
    best_cat = "general"
    best_score = 0

    for category, keywords in rules.items():
        if not keywords:
            continue
        score = 0
        for kw in keywords:
            kw_l = kw.lower()
            if kw_l in title_l:
                score += 3
            elif body_l and kw_l in body_l:
                score += 1
        if score > best_score:
            best_score = score
            best_cat = category

    return best_cat


def extract_msme_signals(text: str) -> MsmeSignals:
    """Extract MSME exemption flag, EMD, and estimated value from tender text."""
    is_exempt = bool(_MSME_EXEMPT_RE.search(text))

    emd_amount: int | None = None
    emd_match = _EMD_AMOUNT_RE.search(text)
    if emd_match:
        emd_amount = _parse_inr_amount(emd_match.group(1), emd_match.group(2))

    est_value: int | None = None
    est_match = _EST_VALUE_RE.search(text)
    if est_match:
        est_value = _parse_inr_amount(est_match.group(1), est_match.group(2))

    return MsmeSignals(
        is_msme_exempt=is_exempt,
        emd_amount_inr=emd_amount,
        estimated_value_inr=est_value,
    )
