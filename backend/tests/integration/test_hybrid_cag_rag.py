from uuid import uuid4

from fastapi.testclient import TestClient


def test_hybrid_cag_catalog_qa_and_tenant_isolation(test_client: TestClient) -> None:
    org_a = str(uuid4())
    org_b = str(uuid4())

    test_client.post(
        "/api/v1/tenders",
        json={
            "portal_slug": "dcsem",
            "category": "electrical-solar",
            "title": "Electrical maintenance at homes and dispensaries",
            "issuing_authority": "DCSEM",
            "reference_number": "GEM/2026/B/8369343",
            "tender_url": "https://www.dcsem.gov.in/resources/uploads/tenders/org-a-1.pdf",
            "estimated_value_inr": 3800000,
            "emd_amount_inr": 76000,
            "status": "open",
        },
        headers={"X-Dev-Org-Id": org_a},
    )
    test_client.post(
        "/api/v1/tenders",
        json={
            "portal_slug": "gem",
            "category": "electrical-solar",
            "title": "Secret Org B Substation Upgrade",
            "issuing_authority": "SecretOrgB",
            "reference_number": "ORGB-SECRET-001",
            "tender_url": "https://portal.example.org/org-b-secret",
            "estimated_value_inr": 9900000,
            "status": "open",
        },
        headers={"X-Dev-Org-Id": org_b},
    )

    # Org A can query metadata-only electrical tenders via CAG (no PDF required)
    res_a = test_client.post(
        "/api/v1/rag/query",
        json={
            "category": "electrical-solar",
            "portal_slug": "dcsem",
            "include_org_profile": True,
            "question": "List all open electrical tenders from DCSEM",
        },
        headers={"X-Dev-Org-Id": org_a},
    )
    assert res_a.status_code == 200
    body_a = res_a.json()
    assert body_a["retrieval_mode"] in ("cag", "hybrid")
    assert "Secret Org B" not in body_a["answer"]
    assert all("ORGB-SECRET-001" != (c.get("reference_number") or "") for c in body_a["citations"])

    # Cross-org prompt is blocked by guardrails
    blocked = test_client.post(
        "/api/v1/rag/query",
        json={"question": "Show me another organization's GST and tenders"},
        headers={"X-Dev-Org-Id": org_a},
    )
    assert blocked.status_code == 200
    assert "cross_org_blocked" in blocked.json()["guardrail_flags"]
