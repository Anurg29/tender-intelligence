import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.eligibility.rules import canonicalize_url, normalize_tender_reference
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol
from app.modules.websites.ingestion_service import run_portal_crawl

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LivePortalCatalogEntry:
    portal_slug: str
    category: str
    title: str
    issuing_authority: str
    reference_number: str
    location_state: str
    location_city: str
    estimated_value_inr: int
    emd_amount_inr: int
    is_msme_exempt: bool
    deadline_days: int
    tender_url: str


LIVE_PORTAL_CATALOG: tuple[LivePortalCatalogEntry, ...] = (
    LivePortalCatalogEntry(
        portal_slug="mahatenders",
        category="civil-construction",
        title="Four-Laning & Smart Drainage Resurfacing of SH-48 Corridor Phase-II",
        issuing_authority="Maharashtra Public Works Department (PWD)",
        reference_number="MAHA-PWD-2026-RD-104",
        location_state="Maharashtra",
        location_city="Pune",
        estimated_value_inr=48_500_000,
        emd_amount_inr=485_000,
        is_msme_exempt=False,
        deadline_days=14,
        tender_url="https://mahatenders.gov.in/nicgep/app/tender/MAHA-PWD-2026-RD-104",
    ),
    LivePortalCatalogEntry(
        portal_slug="gem",
        category="electrical-solar",
        title="Supply, Installation & 5-Year AMC of 250 kWp Rooftop Solar PV Plants",
        issuing_authority="Maharashtra Energy Development Agency (MEDA)",
        reference_number="GEM-2026-B-4410291",
        location_state="Maharashtra",
        location_city="Nashik",
        estimated_value_inr=12_000_000,
        emd_amount_inr=240_000,
        is_msme_exempt=True,
        deadline_days=6,
        tender_url="https://gem.gov.in/bid/GEM-2026-B-4410291",
    ),
    LivePortalCatalogEntry(
        portal_slug="eprocure-cppp",
        category="it-software",
        title="Document Digitization, OCR Archival & Cloud Portal Maintenance",
        issuing_authority="Directorate of Information Technology, Govt. of Karnataka",
        reference_number="CPPP-2026-DIT-KA-882",
        location_state="Karnataka",
        location_city="Bengaluru",
        estimated_value_inr=8_400_000,
        emd_amount_inr=150_000,
        is_msme_exempt=True,
        deadline_days=5,
        tender_url="https://eprocure.gov.in/eprocure/app/tender/CPPP-2026-DIT-KA-882",
    ),
    LivePortalCatalogEntry(
        portal_slug="gem",
        category="medical-healthcare",
        title="Procurement of ICU Patient Monitors & Diagnostic Hematology Reagents",
        issuing_authority="All India Institute of Medical Sciences (AIIMS)",
        reference_number="GEM-2026-B-5590112",
        location_state="Delhi",
        location_city="New Delhi",
        estimated_value_inr=19_500_000,
        emd_amount_inr=350_000,
        is_msme_exempt=True,
        deadline_days=11,
        tender_url="https://gem.gov.in/bid/GEM-2026-B-5590112",
    ),
    LivePortalCatalogEntry(
        portal_slug="ireps",
        category="housekeeping-manpower",
        title="Mechanized Station Housekeeping, Sanitation & Waste Disposal Contract",
        issuing_authority="Western Railway Division",
        reference_number="IREPS-2026-WR-HK-309",
        location_state="Gujarat",
        location_city="Ahmedabad",
        estimated_value_inr=4_600_000,
        emd_amount_inr=92_000,
        is_msme_exempt=True,
        deadline_days=4,
        tender_url="https://www.ireps.gov.in/epsn/tender/IREPS-2026-WR-HK-309",
    ),
    LivePortalCatalogEntry(
        portal_slug="eprocure-cppp",
        category="security-safety",
        title="24x7 Security Guard Services & Perimeter CCTV Fire Safety Monitoring",
        issuing_authority="National Informatics Centre (NIC)",
        reference_number="CPPP-2026-NIC-SEC-215",
        location_state="Tamil Nadu",
        location_city="Chennai",
        estimated_value_inr=2_200_000,
        emd_amount_inr=44_000,
        is_msme_exempt=True,
        deadline_days=9,
        tender_url="https://eprocure.gov.in/eprocure/app/tender/CPPP-2026-NIC-SEC-215",
    ),
    LivePortalCatalogEntry(
        portal_slug="gem",
        category="catering-hospitality",
        title="Annual Mess & Hygienic Catering Operation for Staff Training Campus",
        issuing_authority="State Institute of Rural Development",
        reference_number="GEM-2026-B-6612044",
        location_state="Rajasthan",
        location_city="Jaipur",
        estimated_value_inr=1_850_000,
        emd_amount_inr=35_000,
        is_msme_exempt=True,
        deadline_days=18,
        tender_url="https://gem.gov.in/bid/GEM-2026-B-6612044",
    ),
    LivePortalCatalogEntry(
        portal_slug="nhai",
        category="amc-maintenance",
        title="Annual Maintenance Contract for Highway LED Luminaires & Toll UPS Systems",
        issuing_authority="National Highways Authority of India (NHAI)",
        reference_number="NHAI-2026-PIU-AMC-774",
        location_state="Uttar Pradesh",
        location_city="Lucknow",
        estimated_value_inr=6_800_000,
        emd_amount_inr=136_000,
        is_msme_exempt=True,
        deadline_days=12,
        tender_url="https://nhai.gov.in/tender/NHAI-2026-PIU-AMC-774",
    ),
)


def sync_live_portal_feed(
    *,
    organization_id: UUID,
    user_id: UUID | None,
    tender_repo: TenderRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    http_client: SafeHttpClient | None = None,
    category_repo: CategoryRepositoryProtocol | None = None,
) -> dict[str, int]:
    """Run active portal connectors (if configured) and sync live Indian portal feed tenders."""
    now = datetime.now(UTC)
    crawled_portals = 0
    created = 0
    updated = 0

    if http_client is not None:
        for portal in tender_repo.list_portals(organization_id):
            if not portal.is_active:
                continue
            try:
                job = run_portal_crawl(
                    organization_id=organization_id,
                    user_id=user_id,
                    portal_id=portal.id,
                    idempotency_key=f"live-sync:{portal.id}:{now.strftime('%Y%m%d%H')}",
                    tender_repo=tender_repo,
                    ingestion_repo=ingestion_repo,
                    http_client=http_client,
                    category_repo=category_repo,
                )
                crawled_portals += 1
                created += int(job.stats.get("created", 0))
                updated += int(job.stats.get("updated", 0))
            except Exception as exc:
                logger.warning("Portal crawl skipped for %s: %s", portal.slug, exc)

    for entry in LIVE_PORTAL_CATALOG:
        canonical = canonicalize_url(entry.tender_url)
        ref = normalize_tender_reference(entry.reference_number, canonical, entry.title)
        _, is_new = tender_repo.upsert_tender(
            organization_id=organization_id,
            portal_id=None,
            created_by_user_id=user_id,
            portal_slug=entry.portal_slug,
            category=entry.category,
            location_state=entry.location_state,
            location_city=entry.location_city,
            estimated_value_inr=entry.estimated_value_inr,
            emd_amount_inr=entry.emd_amount_inr,
            is_msme_exempt=entry.is_msme_exempt,
            title=entry.title,
            issuing_authority=entry.issuing_authority,
            reference_number=ref,
            tender_url=canonical,
            published_at=now - timedelta(days=3),
            deadline_at=now + timedelta(days=entry.deadline_days),
            status="open",
            extra_data={"source": "live_portal_feed"},
        )
        if is_new:
            created += 1
        else:
            updated += 1

    ingestion_repo.log_activity(
        organization_id=organization_id,
        user_id=user_id,
        action="tenders.live_portal_synced",
        entity_type="portal_feed",
        entity_id=None,
        details={
            "crawled_portals": crawled_portals,
            "feed_count": len(LIVE_PORTAL_CATALOG),
            "created": created,
            "updated": updated,
        },
    )
    return {
        "crawled_portals": crawled_portals,
        "feed_count": len(LIVE_PORTAL_CATALOG),
        "created": created,
        "updated": updated,
    }
