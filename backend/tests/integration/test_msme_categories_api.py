from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.websites.connectors.base import SafeHttpClient
from tests.conftest import (
    InMemoryAuthRepository,
    InMemoryCategoryRepository,
    InMemoryIngestionRepository,
    InMemoryOrgRepository,
    InMemoryReportingRepository,
    InMemoryTenderRepository,
    public_dns_resolver,
)


def test_all_categories_msme_filters_and_org_profile_suggestions() -> None:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="msme-category-test-jwt-secret-min-32-chars",
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo, auth_repo)
    app.state.category_repo = InMemoryCategoryRepository()
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    with TestClient(app) as client:
        cats = client.get("/api/v1/organizations/categories")
        assert cats.status_code == 200
        assert "electrical-solar" in cats.json()
        assert "housekeeping-manpower" in cats.json()

        master_cats = client.get("/api/v1/categories")
        assert master_cats.status_code == 200
        assert any(c["slug"] == "electrical-solar" and c["keywords"] for c in master_cats.json())

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "msme-owner@example.com",
                "password": "StrongPassword123",
                "full_name": "Ramesh Electricals",
                "organization_name": "Ramesh Solar MSME",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Set small business MSME preferences
        prof = client.patch(
            "/api/v1/organizations/me",
            headers=headers,
            json={
                "business_categories": ["electrical-solar", "amc-maintenance"],
                "preferred_states": ["Maharashtra"],
                "annual_turnover_inr": 4_000_000,
                "is_msme_registered": True,
                "max_emd_inr": 100_000,
            },
        )
        assert prof.status_code == 200
        assert prof.json()["is_msme_registered"] is True

        # Create multi-category tenders (1 auto-categorized solar + MSME exempt, 1 road, 1 high EMD)
        t_solar = client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "mahatenders",
                "title": "Installation of Solar Street Lights in Nashik",
                "location_state": "Maharashtra",
                "estimated_value_inr": 1_800_000,
                "emd_amount_inr": 35_000,
                "is_msme_exempt": True,
                "reference_number": "SOL-MH-1",
                "tender_url": "https://portal.example.org/sol-mh-1",
            },
        ).json()
        assert t_solar["category"] == "electrical-solar"

        t_road = client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "mahatenders",
                "title": "Widening of Highway Road Section B",
                "location_state": "Gujarat",
                "estimated_value_inr": 90_000_000,
                "emd_amount_inr": 900_000,
                "is_msme_exempt": False,
                "reference_number": "RD-GJ-2",
                "tender_url": "https://portal.example.org/rd-gj-2",
            },
        ).json()
        assert t_road["category"] == "civil-construction"

        # Filter by category + msme_exempt + max_emd
        filtered = client.get(
            "/api/v1/tenders",
            headers=headers,
            params={
                "category": "electrical-solar",
                "msme_exempt": "true",
                "max_emd": 50_000,
            },
        ).json()
        assert len(filtered["items"]) == 1
        assert filtered["items"][0]["id"] == t_solar["id"]

        # Summary breaks down by category and MSME count
        summary = client.get("/api/v1/tenders/summary", headers=headers).json()
        assert summary["msme_exempt_count"] == 1
        assert {c["category"] for c in summary["by_category"]} == {
            "electrical-solar",
            "civil-construction",
        }

        # Add custom category in category_master and verify tender classification uses it
        added_cat = client.post(
            "/api/v1/categories",
            headers=headers,
            json={
                "slug": "water-pipeline",
                "display_name": "Water Supply & Pipelines",
                "description": "Jal Jeevan Mission, overhead tanks, and rural water pipelines.",
                "keywords": ["jal jeevan", "water tank", "hdpe pipe"],
                "sort_order": 15,
            },
        )
        assert added_cat.status_code == 200
        assert added_cat.json()["slug"] == "water-pipeline"

        t_water = client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "mahatenders",
                "title": "Jal Jeevan Overhead Water Tank Construction",
                "reference_number": "WTR-MH-3",
                "tender_url": "https://portal.example.org/wtr-mh-3",
            },
        )
        assert t_water.status_code == 200
        assert t_water.json()["category"] == "water-pipeline"

        # Suggestions prioritize the MSME-exempt solar tender in Maharashtra
        sugg = client.get("/api/v1/tenders/suggestions", headers=headers).json()["items"]
        assert sugg[0]["tender"]["id"] == t_solar["id"]
        assert "MSME EMD Exempt" in sugg[0]["reason"]
