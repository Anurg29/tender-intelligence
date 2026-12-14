from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


def test_keyset_pagination_and_summary_reporting(test_client: TestClient) -> None:
    tenant_id = str(uuid4())
    headers = {"X-Dev-Tenant-Id": tenant_id}
    now = datetime.now(UTC)

    # Register source so join metadata is populated on GET /tenders/{id}
    src = test_client.post(
        "/api/v1/ingestion/sources",
        headers=headers,
        json={
            "portal_name": "National Portal",
            "portal_key": "nat_portal",
            "base_url": "https://portal.example.org/list",
            "allowed_domains": ["portal.example.org"],
        },
    ).json()

    created_ids: list[str] = []
    statuses = ["open", "open", "closed", "amended", "cancelled"]
    for idx, st in enumerate(statuses):
        deadline = (now + timedelta(days=3)).isoformat() if idx == 0 else None
        resp = test_client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_id": "nat_portal" if idx < 4 else "state_portal",
                "source_id": src["id"] if idx == 0 else None,
                "title": f"Tender Item {idx}",
                "tender_reference": f"REF-{idx}",
                "notice_url": f"https://portal.example.org/tenders/{idx}",
                "deadline": deadline,
                "status": st,
            },
        )
        assert resp.status_code == 200
        created_ids.append(resp.json()["id"])

    # Detail join check
    detail = test_client.get(f"/api/v1/tenders/{created_ids[0]}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["source_portal_name"] == "National Portal"
    assert detail.json()["source_base_url"] == "https://portal.example.org/list"

    # Keyset pagination across limit=2 pages (5 items -> 2 + 2 + 1)
    seen: list[str] = []
    cursor: str | None = None
    for expected_count, expected_more in [(2, True), (2, True), (1, False)]:
        params: dict[str, str | int] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = test_client.get("/api/v1/tenders", headers=headers, params=params).json()
        assert len(page["items"]) == expected_count
        assert page["has_more"] is expected_more
        seen.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]

    assert len(seen) == 5
    assert set(seen) == set(created_ids)

    # Malformed cursor rejected cleanly with 400
    bad_cursor = test_client.get(
        "/api/v1/tenders", headers=headers, params={"cursor": "bad-cursor"}
    )
    assert bad_cursor.status_code == 400

    # Summary reporting endpoint
    summary = test_client.get("/api/v1/tenders/summary", headers=headers)
    assert summary.status_code == 200
    s = summary.json()
    assert s["total_tenders"] == 5
    assert s["open_count"] == 2
    assert s["closed_count"] == 1
    assert s["amended_count"] == 1
    assert s["cancelled_count"] == 1
    assert s["closing_within_7_days"] == 1
    assert s["by_portal"][0]["portal_id"] == "nat_portal"
    assert s["by_portal"][0]["total"] == 4
