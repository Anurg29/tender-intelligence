from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


def test_keyset_pagination_and_summary_reporting(test_client: TestClient) -> None:
    org_id = str(uuid4())
    headers = {"X-Dev-Org-Id": org_id}
    now = datetime.now(UTC)

    portal = test_client.post(
        "/api/v1/ingestion/portals",
        headers=headers,
        json={
            "name": "National Portal",
            "slug": "nat_portal",
            "listing_url": "https://portal.example.org/list",
            "allowed_domains": ["portal.example.org"],
        },
    ).json()

    created_ids: list[str] = []
    statuses = ["open", "open", "closed", "amended", "cancelled"]
    for idx, st in enumerate(statuses):
        deadline_at = (now + timedelta(days=3)).isoformat() if idx == 0 else None
        resp = test_client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "nat_portal" if idx < 4 else "state_portal",
                "portal_id": portal["id"] if idx == 0 else None,
                "title": f"Tender Item {idx}",
                "reference_number": f"REF-{idx}",
                "tender_url": f"https://portal.example.org/tenders/{idx}",
                "deadline_at": deadline_at,
                "status": st,
            },
        )
        assert resp.status_code == 200
        created_ids.append(resp.json()["id"])

    detail = test_client.get(f"/api/v1/tenders/{created_ids[0]}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["portal_name"] == "National Portal"
    assert detail.json()["portal_listing_url"] == "https://portal.example.org/list"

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

    bad_cursor = test_client.get(
        "/api/v1/tenders", headers=headers, params={"cursor": "bad-cursor"}
    )
    assert bad_cursor.status_code == 400

    summary = test_client.get("/api/v1/tenders/summary", headers=headers)
    assert summary.status_code == 200
    s = summary.json()
    assert s["total_tenders"] == 5
    assert s["open_count"] == 2
    assert s["closed_count"] == 1
    assert s["amended_count"] == 1
    assert s["cancelled_count"] == 1
    assert s["closing_within_7_days"] == 1
    assert s["by_portal"][0]["portal_slug"] == "nat_portal"
    assert s["by_portal"][0]["total"] == 4
