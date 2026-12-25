from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.websites.connectors.base import SafeHttpClient
from tests.conftest import (
    InMemoryAuthRepository,
    InMemoryIngestionRepository,
    InMemoryReportingRepository,
    InMemoryTenderRepository,
    public_dns_resolver,
)


def test_health_endpoint(test_client: TestClient) -> None:
    res = test_client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_create_upsert_and_org_isolation(test_client: TestClient) -> None:
    org_a = str(uuid4())
    org_b = str(uuid4())

    payload = {
        "portal_slug": "nic_eproc",
        "title": "Smart Classroom Hardware Supply",
        "issuing_authority": "Education Dept",
        "reference_number": "EDU-2026-99",
        "tender_url": "https://portal.example.org/tenders/99?utm_source=email",
        "status": "open",
    }

    r1 = test_client.post("/api/v1/tenders", json=payload, headers={"X-Dev-Org-Id": org_a})
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["tender_url"] == "https://portal.example.org/tenders/99"

    payload["title"] = "Smart Classroom Hardware Supply (Revised)"
    r2 = test_client.post("/api/v1/tenders", json=payload, headers={"X-Dev-Org-Id": org_a})
    assert r2.status_code == 200
    assert r2.json()["id"] == body1["id"]
    assert r2.json()["title"] == "Smart Classroom Hardware Supply (Revised)"

    list_a = test_client.get("/api/v1/tenders", headers={"X-Dev-Org-Id": org_a})
    assert list_a.status_code == 200
    assert len(list_a.json()["items"]) == 1

    get_b = test_client.get(
        f"/api/v1/tenders/{body1['id']}",
        headers={"X-Dev-Org-Id": org_b},
    )
    assert get_b.status_code == 404


def test_bulk_create_upsert_and_org_isolation(test_client: TestClient) -> None:
    org_a = str(uuid4())
    org_b = str(uuid4())

    payload = {
        "items": [
            {
                "portal_slug": "dcsem",
                "category": "electrical-solar",
                "title": "Electrical maintenance at homes",
                "reference_number": "BULK-001",
                "tender_url": "https://portal.example.org/tenders/bulk-1",
                "status": "open",
            },
            {
                "portal_slug": "dcsem",
                "category": "civil-construction",
                "title": "Open well maintenance",
                "reference_number": "BULK-002",
                "tender_url": "https://portal.example.org/tenders/bulk-2",
                "deadline_at": None,
                "status": "open",
            },
        ]
    }

    r1 = test_client.post("/api/v1/tenders/bulk", json=payload, headers={"X-Dev-Org-Id": org_a})
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["total"] == 2
    assert body1["created"] == 2
    assert body1["updated"] == 0
    assert body1["failed"] == 0
    assert len(body1["items"]) == 2

    # Re-sending updates existing records idempotently
    payload["items"][0]["title"] = "Electrical maintenance at homes (Revised)"
    r2 = test_client.post("/api/v1/tenders/bulk", json=payload, headers={"X-Dev-Org-Id": org_a})
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["created"] == 0
    assert body2["updated"] == 2
    assert body2["failed"] == 0
    assert body2["items"][0]["title"] == "Electrical maintenance at homes (Revised)"

    # Isolated from other organizations
    list_b = test_client.get("/api/v1/tenders", headers={"X-Dev-Org-Id": org_b})
    assert list_b.status_code == 200
    assert list_b.json()["items"] == []


def test_jwt_auth_enforcement_when_bypass_disabled() -> None:
    secret = "test-super-secret-jwt-key-minimum-32-bytes"
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret=secret,
    )
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = InMemoryAuthRepository()
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo)
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    org_id = str(uuid4())
    valid_token = jwt.encode(
        {"sub": str(uuid4()), "organization_id": org_id}, secret, algorithm="HS256"
    )
    no_org_token = jwt.encode({"sub": str(uuid4())}, secret, algorithm="HS256")

    with TestClient(app) as client:
        assert client.get("/api/v1/tenders").status_code == 401
        assert (
            client.get(
                "/api/v1/tenders",
                headers={"Authorization": f"Bearer {no_org_token}"},
            ).status_code
            == 403
        )
        ok = client.get(
            "/api/v1/tenders",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert ok.status_code == 200
        assert ok.json()["items"] == []
