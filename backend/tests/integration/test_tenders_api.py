from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from app.connectors.base import SafeHttpClient
from app.core.config import Settings
from app.main import create_app
from tests.conftest import (
    InMemoryIngestionRepository,
    InMemoryReportingRepository,
    InMemoryTenderRepository,
    public_dns_resolver,
)


def test_health_endpoint(test_client: TestClient) -> None:
    res = test_client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_create_upsert_and_tenant_isolation(test_client: TestClient) -> None:
    tenant_a = str(uuid4())
    tenant_b = str(uuid4())

    payload = {
        "portal_id": "nic_eproc",
        "title": "Smart Classroom Hardware Supply",
        "authority": "Education Dept",
        "tender_reference": "EDU-2026-99",
        "notice_url": "https://portal.example.org/tenders/99?utm_source=email",
        "status": "open",
    }

    r1 = test_client.post("/api/v1/tenders", json=payload, headers={"X-Dev-Tenant-Id": tenant_a})
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["notice_url"] == "https://portal.example.org/tenders/99"

    payload["title"] = "Smart Classroom Hardware Supply (Revised)"
    r2 = test_client.post("/api/v1/tenders", json=payload, headers={"X-Dev-Tenant-Id": tenant_a})
    assert r2.status_code == 200
    assert r2.json()["id"] == body1["id"]
    assert r2.json()["title"] == "Smart Classroom Hardware Supply (Revised)"

    list_a = test_client.get("/api/v1/tenders", headers={"X-Dev-Tenant-Id": tenant_a})
    assert list_a.status_code == 200
    assert len(list_a.json()["items"]) == 1

    get_b = test_client.get(
        f"/api/v1/tenders/{body1['id']}",
        headers={"X-Dev-Tenant-Id": tenant_b},
    )
    assert get_b.status_code == 404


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
    app.state.tender_repo = tender_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo)
    app.state.ingestion_repo = InMemoryIngestionRepository()
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    tenant_id = str(uuid4())
    valid_token = jwt.encode({"sub": "user-1", "tenant_id": tenant_id}, secret, algorithm="HS256")
    no_tenant_token = jwt.encode({"sub": "user-1"}, secret, algorithm="HS256")

    with TestClient(app) as client:
        assert client.get("/api/v1/tenders").status_code == 401
        assert (
            client.get(
                "/api/v1/tenders",
                headers={"Authorization": f"Bearer {no_tenant_token}"},
            ).status_code
            == 403
        )
        ok = client.get(
            "/api/v1/tenders",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert ok.status_code == 200
        assert ok.json()["items"] == []
