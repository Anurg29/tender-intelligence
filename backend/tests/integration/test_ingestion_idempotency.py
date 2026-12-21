import httpx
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


def test_repeat_portal_crawl_is_idempotent(sample_portal_html: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=sample_portal_html,
            headers={"content-type": "text/html; charset=utf-8"},
        )

    settings = Settings(app_env="test", database_url="", allow_dev_auth_bypass=True)
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = InMemoryAuthRepository()
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo)
    app.state.http_client = SafeHttpClient(
        transport=httpx.MockTransport(handler),
        resolver=public_dns_resolver,
    )

    with TestClient(app) as client:
        portal_res = client.post(
            "/api/v1/ingestion/portals",
            json={
                "name": "Example Public Portal",
                "slug": "example_portal",
                "listing_url": "https://portal.example.org/tenders",
                "allowed_domains": ["portal.example.org"],
                "scraper_config": {"listing_mode": "inline_rows"},
            },
        )
        assert portal_res.status_code == 201
        portal_id = portal_res.json()["id"]

        run1 = client.post(
            "/api/v1/ingestion/runs",
            json={"portal_id": portal_id, "idempotency_key": "run-1"},
        )
        assert run1.status_code == 200
        body1 = run1.json()
        assert body1["status"] == "succeeded"
        assert body1["stats"] == {"discovered": 2, "created": 2, "updated": 0, "failed": 0}

        run2 = client.post(
            "/api/v1/ingestion/runs",
            json={"portal_id": portal_id, "idempotency_key": "run-2"},
        )
        assert run2.status_code == 200
        body2 = run2.json()
        assert body2["status"] == "succeeded"
        assert body2["stats"] == {"discovered": 2, "created": 0, "updated": 2, "failed": 0}

        tenders = client.get("/api/v1/tenders").json()
        assert len(tenders["items"]) == 2

        run2_replay = client.post(
            "/api/v1/ingestion/runs",
            json={"portal_id": portal_id, "idempotency_key": "run-2"},
        )
        assert run2_replay.status_code == 200
        assert run2_replay.json()["run_id"] == body2["run_id"]

        fetched = client.get(f"/api/v1/ingestion/runs/{body2['run_id']}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "succeeded"


def test_ssrf_redirect_records_failed_crawl_job() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8000/admin"})

    settings = Settings(app_env="test", database_url="", allow_dev_auth_bypass=True)
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = InMemoryAuthRepository()
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo)
    app.state.http_client = SafeHttpClient(
        transport=httpx.MockTransport(handler),
        resolver=public_dns_resolver,
    )

    with TestClient(app) as client:
        portal_res = client.post(
            "/api/v1/ingestion/portals",
            json={
                "name": "Evil Redirect Portal",
                "slug": "evil_portal",
                "listing_url": "https://portal.example.org/tenders",
                "allowed_domains": ["portal.example.org"],
            },
        )
        portal_id = portal_res.json()["id"]

        run = client.post("/api/v1/ingestion/runs", json={"portal_id": portal_id})
        assert run.status_code == 200
        body = run.json()
        assert body["status"] == "failed"
        assert body["error_code"] == "SSRF_BLOCKED"
