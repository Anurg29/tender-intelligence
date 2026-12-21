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
    InMemoryWebsiteRepository,
    public_dns_resolver,
)


def test_store_website_url_4hr_sync_and_atomic_index_swap() -> None:
    pages = {
        "v1": "<html><title>Tender Notice</title><body>EMD is INR 1,00,000.</body></html>",
        "v2": (
            "<html><title>Tender Notice</title>"
            "<body>Corrigendum: EMD is INR 2,50,000.</body></html>"
        ),
    }
    state = {"version": "v1"}

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=pages[state["version"]],
            headers={"content-type": "text/html; charset=utf-8"},
        )

    settings = Settings(app_env="test", database_url="", allow_dev_auth_bypass=True)
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    website_repo = InMemoryWebsiteRepository()
    app.state.auth_repo = InMemoryAuthRepository()
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo)
    app.state.website_repo = website_repo
    app.state.embed_fn = lambda texts: [[0.02] * 768 for _ in texts]
    app.state.http_client = SafeHttpClient(
        transport=httpx.MockTransport(handler),
        resolver=public_dns_resolver,
    )

    with TestClient(app) as client:
        # 1) Store website URL in DB with 4-hour sync interval
        created = client.post(
            "/api/v1/websites",
            json={
                "name": "MeitY RFP Page",
                "website_url": "https://portal.example.org/rfp/1",
                "sync_interval_hours": 4,
            },
        )
        assert created.status_code == 201
        website_id = created.json()["id"]
        assert created.json()["sync_interval_hours"] == 4

        # 2) Sync due URL directly from DB -> indexes v1 chunks
        due_runs = client.post("/api/v1/websites/sync-due")
        assert due_runs.status_code == 200
        r1 = due_runs.json()[0]
        assert r1["status"] == "ok"
        assert r1["content_changed"] is True
        assert r1["chunks_indexed"] == 1
        v1_id = r1["new_version_id"]

        # 3) Immediate sync with unchanged page skips re-indexing
        r_unchanged = client.post(f"/api/v1/websites/{website_id}/sync").json()
        assert r_unchanged["status"] == "unchanged"
        assert r_unchanged["content_changed"] is False

        # 4) Website content changes -> new sync switches active index to v2
        state["version"] = "v2"
        r2 = client.post(f"/api/v1/websites/{website_id}/sync").json()
        assert r2["status"] == "ok"
        assert r2["content_changed"] is True
        v2_id = r2["new_version_id"]
        assert v2_id != v1_id

        old_chunks = [c for c in website_repo.chunks if str(c["document_version_id"]) == v1_id]
        new_chunks = [c for c in website_repo.chunks if str(c["document_version_id"]) == v2_id]
        assert len(old_chunks) == 1
        assert len(new_chunks) == 1
        assert all(c["is_current"] is False for c in old_chunks)
        assert all(c["is_current"] is True for c in new_chunks)
        assert "Corrigendum" in new_chunks[0]["content"]
