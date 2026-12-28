from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.boq.repository import InMemoryBoqRepository
from app.modules.websites.connectors.base import SafeHttpClient
from app.shared.storage.object_store import LocalDiskObjectStorage
from tests.conftest import (
    InMemoryAuthRepository,
    InMemoryIngestionRepository,
    InMemoryOrgRepository,
    InMemoryReportingRepository,
    InMemoryTenderRepository,
    public_dns_resolver,
)


def _make_sample_xlsx() -> bytes:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOQ"
    ws.append(["Sl No", "Description", "Qty", "Unit", "Est Rate", "Est Amount"])
    ws.append(["1", "Supply of LED Luminaire", 10, "Nos", 2000, 20000])
    ws.append(["2", "Installation Work", 10, "Nos", 500, 5000])
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_boq_upload_revision_quotation_versioning_isolation_and_export(tmp_path: Path) -> None:
    xlsx_bytes = _make_sample_xlsx()
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=True,
        local_storage_dir=str(tmp_path / "storage"),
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
    app.state.boq_repo = InMemoryBoqRepository()
    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    org_a = str(uuid4())
    org_b = str(uuid4())

    with TestClient(app) as client:
        # Ensure org exists in in-memory org repo for PDF/XLSX export
        t_res = client.post(
            "/api/v1/tenders",
            headers={"X-Dev-Org-Id": org_a},
            json={
                "portal_slug": "dcsem",
                "title": "LED Retrofit Works",
                "reference_number": "BOQ-TEST-01",
                "tender_url": "https://portal.example.org/boq-test-01",
            },
        )
        assert t_res.status_code == 200
        tender_id = t_res.json()["id"]

        up = client.post(
            f"/api/v1/boq/tenders/{tender_id}/upload",
            headers={"X-Dev-Org-Id": org_a},
            files={
                "file": (
                    "boq.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert up.status_code == 201
        body = up.json()
        assert len(body["items"]) == 2
        item1_id = body["items"][0]["id"]

        # Manual correction keeps original value immutable
        rev = client.post(
            f"/api/v1/boq/tenders/{tender_id}/items/{item1_id}/revisions",
            headers={"X-Dev-Org-Id": org_a},
            json={
                "description": "Supply of LED Luminaire (Updated)",
                "quantity": 12,
                "unit": "Nos",
                "estimated_rate": 2100,
                "reason": "Verified against addendum",
            },
        )
        assert rev.status_code == 200
        assert rev.json()["quantity"] == "10"
        assert rev.json()["effective_quantity"] == "12"
        assert rev.json()["revision_count"] == 1

        # Cross-org isolation: Org B cannot view Org A's BOQ items
        org_b_items = client.get(
            f"/api/v1/boq/tenders/{tender_id}/items",
            headers={"X-Dev-Org-Id": org_b},
        )
        assert org_b_items.status_code == 200
        assert org_b_items.json() == []

        # Create quotation, reject negative rate, update with configurable GST & version snapshot
        q_res = client.post(
            f"/api/v1/boq/tenders/{tender_id}/quotations",
            headers={"X-Dev-Org-Id": org_a},
            json={"boq_document_id": body["document"]["id"], "title": "Bid Quote"},
        )
        assert q_res.status_code == 201
        qid = q_res.json()["id"]

        bad = client.patch(
            f"/api/v1/boq/quotations/{qid}",
            headers={"X-Dev-Org-Id": org_a},
            json={"items": [{"boq_item_id": item1_id, "quoted_rate": -10}]},
        )
        assert bad.status_code == 422

        upd = client.patch(
            f"/api/v1/boq/quotations/{qid}",
            headers={"X-Dev-Org-Id": org_a},
            json={
                "items": [{"boq_item_id": item1_id, "quoted_rate": 1000}],
                "adjustments": [
                    {
                        "adjustment_type": "tax",
                        "label": "GST",
                        "calc_mode": "percent",
                        "value": 18,
                    }
                ],
                "create_version_snapshot": True,
                "version_note": "Initial pricing",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["subtotal_amount"] == "12000.00"
        assert upd.json()["tax_total"] == "2160.00"
        assert upd.json()["grand_total"] == "14160.00"
        assert upd.json()["current_version"] == 2

        # Org B cannot access Org A's quotation
        assert (
            client.get(f"/api/v1/boq/quotations/{qid}", headers={"X-Dev-Org-Id": org_b}).status_code
            == 404
        )

        # Approval workflow
        app_res = client.post(
            f"/api/v1/boq/quotations/{qid}/approvals",
            headers={"X-Dev-Org-Id": org_a},
            json={"decision": "approved", "comments": "Reviewed by director"},
        )
        assert app_res.status_code == 200
        assert app_res.json()["status"] == "approved"
