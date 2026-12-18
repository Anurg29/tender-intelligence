from fastapi.testclient import TestClient


def test_demo_workspace_search_certificates_corrigendum_updates_and_decisions(
    test_client: TestClient,
) -> None:
    # 1. Start isolated demo contractor sandbox (Vidarbha Civil Works)
    demo_res = test_client.post("/api/v1/auth/demo")
    assert demo_res.status_code == 201, demo_res.text
    headers = {"Authorization": f"Bearer {demo_res.json()['access_token']}"}

    # 2. Server-side search + sort + shortlist ('My tenders')
    all_res = test_client.get("/api/v1/tenders?q=Amravati&sort=closing_soon", headers=headers)
    assert all_res.status_code == 200
    items = all_res.json()["items"]
    assert len(items) == 1
    tender_id = items[0]["id"]
    assert items[0]["reference_number"] == "DEMO-101"

    saved_res = test_client.get("/api/v1/tenders?saved_only=true", headers=headers)
    assert saved_res.status_code == 200
    assert len(saved_res.json()["items"]) == 1
    assert saved_res.json()["items"][0]["id"] == tender_id

    # 3. Saved searches (Save search -> alerts)
    list_ss = test_client.get("/api/v1/tenders/saved-searches", headers=headers)
    assert list_ss.status_code == 200
    assert len(list_ss.json()) >= 1

    new_ss = test_client.post(
        "/api/v1/tenders/saved-searches",
        headers=headers,
        json={
            "search_name": "Nagpur Drain Works",
            "search_filters": {"location_city": "Nagpur"},
            "alerts_enabled": True,
        },
    )
    assert new_ss.status_code == 201
    search_id = new_ss.json()["id"]
    del_ss = test_client.delete(f"/api/v1/tenders/saved-searches/{search_id}", headers=headers)
    assert del_ss.status_code == 204

    # 4. Dashboard urgent return action queue
    queue_res = test_client.get("/api/v1/tenders/action-queue", headers=headers)
    assert queue_res.status_code == 200
    queue_kinds = {item["kind"] for item in queue_res.json()["items"]}
    assert "recheck_decision" in queue_kinds

    # 5. Document Source Viewer excerpt (p. 14 Clause 4.2 in NIT.pdf)
    docs_res = test_client.get(f"/api/v1/documents?tender_id={tender_id}", headers=headers)
    assert docs_res.status_code == 200
    docs = docs_res.json()
    nit_doc = next(d for d in docs if d["filename"] == "NIT.pdf")
    excerpt_res = test_client.get(
        f"/api/v1/documents/{nit_doc['id']}/excerpt?page=14",
        headers=headers,
    )
    assert excerpt_res.status_code == 200
    excerpt = excerpt_res.json()
    assert excerpt["page_number"] == 14
    assert "50 lakh" in excerpt["page_text"]
    assert "Clause 4.2 Financial eligibility" in excerpt["sections"]

    # 6. Corrigendum Updates diff table (V1 Rs. 50 lakh -> Corrigendum Rs. 70 lakh)
    updates_res = test_client.get(f"/api/v1/tenders/{tender_id}/updates", headers=headers)
    assert updates_res.status_code == 200
    updates = updates_res.json()
    assert updates["recheck_required"] is True
    assert updates["latest_amendment_filename"] == "Corrigendum_01.pdf"
    turnover_diff = next(d for d in updates["diffs"] if d["field"] == "Minimum average turnover")
    assert turnover_diff["original_value"] == "5000000"
    assert turnover_diff["updated_value"] == "7000000"
    assert turnover_diff["changed"] is True

    # 7. Upload Contractor Registration certificate & Recheck Eligibility
    cert_res = test_client.post(
        "/api/v1/organizations/me/certificates",
        headers=headers,
        data={
            "certificate_type": "contractor_registration",
            "certificate_title": "PWD Class-IV Contractor Registration",
            "verification_status": "verified",
        },
        files={"file": ("pwd_registration.pdf", b"%PDF-1.4 fake cert bytes", "application/pdf")},
    )
    assert cert_res.status_code == 201, cert_res.text
    cert_id = cert_res.json()["id"]

    certs_list = test_client.get("/api/v1/organizations/me/certificates", headers=headers)
    assert certs_list.status_code == 200
    assert any(c["id"] == cert_id for c in certs_list.json())

    recheck_res = test_client.post(
        f"/api/v1/tenders/{tender_id}/eligibility/recheck",
        headers=headers,
    )
    assert recheck_res.status_code == 200
    el = recheck_res.json()
    assert el["recheck_required"] is False
    # Corrigendum raised min turnover to 70L while company has 62L -> fails turnover rule
    turnover_chk = next(c for c in el["checks"] if c["code"] == "turnover")
    assert turnover_chk["result_label"] == "fail"
    assert el["eligible"] is False

    # 8. Record final Bid Decision (No Bid / Hold / Bid with reason & official portal check)
    dec_res = test_client.post(
        f"/api/v1/tenders/{tender_id}/decision",
        headers=headers,
        json={
            "bid_decision": "no_bid",
            "decision_reason": "Turnover gap of Rs. 8 lakh after Corrigendum 01.",
            "portal_deadline_verified": True,
        },
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["bid_decision"] == "no_bid"
    assert dec_res.json()["portal_deadline_verified"] is True
    assert dec_res.json()["recheck_required"] is False

    get_dec = test_client.get(f"/api/v1/tenders/{tender_id}/decision", headers=headers)
    assert get_dec.status_code == 200
    assert get_dec.json()["bid_decision"] == "no_bid"
