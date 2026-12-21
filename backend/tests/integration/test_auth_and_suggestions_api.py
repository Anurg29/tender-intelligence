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


def _strict_client() -> TestClient:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="super-secret-jwt-key-for-auth-tests-32b",
        resend_api="",
        resend_api_key="",
    )
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = InMemoryAuthRepository()
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo)
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)
    return TestClient(app)


def test_register_login_me_and_activity_suggestions() -> None:
    with _strict_client() as client:
        reg1 = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Alice@Example.com",
                "password": "StrongPassword123",
                "full_name": "Alice Doe",
                "organization_name": "Alice Tenders Org",
            },
        )
        assert reg1.status_code == 201
        token1 = reg1.json()["access_token"]
        user1 = reg1.json()["user"]
        assert user1["email"] == "alice@example.com"
        assert "password_hash" not in user1
        assert reg1.json()["expires_in"] == 15 * 60
        assert len(reg1.json()["refresh_token"]) >= 32

        profile = client.patch(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token1}"},
            json={"phone_number": "+919999999999", "job_title": "Bid Manager"},
        )
        assert profile.status_code == 200
        assert profile.json()["job_title"] == "Bid Manager"

        refreshed = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": reg1.json()["refresh_token"]},
        )
        assert refreshed.status_code == 200
        assert refreshed.json()["access_token"] != token1
        # Refresh tokens rotate; replay of an old token is rejected.
        replay = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": reg1.json()["refresh_token"]},
        )
        assert replay.status_code == 401

        # Duplicate email fails cleanly
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "password": "AnotherPassword123",
                "full_name": "Alice 2",
            },
        )
        assert dup.status_code == 409

        # Wrong password fails with 401
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "WrongPassword"},
        )
        assert bad_login.status_code == 401

        # Valid login initiates OTP challenge, then verify-otp issues token & updates last_login_at
        good_login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "StrongPassword123"},
        )
        assert good_login.status_code == 200
        login_data = good_login.json()
        assert login_data["status"] == "otp_required"
        verified = client.post(
            "/api/v1/auth/verify-otp",
            json={"challenge_id": login_data["challenge_id"], "otp_code": login_data["dev_otp"]},
        )
        assert verified.status_code == 200
        assert verified.json()["user"]["last_login_at"] is not None

        headers1 = {"Authorization": f"Bearer {token1}"}
        me = client.get("/api/v1/auth/me", headers=headers1)
        assert me.status_code == 200
        assert me.json()["organization_id"] == user1["organization_id"]

        # Register a second isolated user/org
        reg2 = client.post(
            "/api/v1/auth/register",
            json={
                "email": "bob@example.com",
                "password": "StrongPassword123",
                "full_name": "Bob Smith",
            },
        )
        assert reg2.status_code == 201
        headers2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

        # Alice creates 3 tenders across 2 authorities
        t_solar_1 = client.post(
            "/api/v1/tenders",
            headers=headers1,
            json={
                "portal_slug": "central_portal",
                "title": "Solar Rooftop Tender 1",
                "issuing_authority": "Ministry of Energy",
                "reference_number": "SOL-1",
                "tender_url": "https://portal.example.org/sol-1",
            },
        ).json()["id"]
        t_solar_2 = client.post(
            "/api/v1/tenders",
            headers=headers1,
            json={
                "portal_slug": "central_portal",
                "title": "Solar Rooftop Tender 2",
                "issuing_authority": "Ministry of Energy",
                "reference_number": "SOL-2",
                "tender_url": "https://portal.example.org/sol-2",
            },
        ).json()["id"]
        t_road = client.post(
            "/api/v1/tenders",
            headers=headers1,
            json={
                "portal_slug": "state_portal",
                "title": "Highway Expansion Tender",
                "issuing_authority": "Highways Dept",
                "reference_number": "HWY-1",
                "tender_url": "https://portal.example.org/hwy-1",
            },
        ).json()["id"]

        # Bob cannot see Alice's tenders
        assert client.get(f"/api/v1/tenders/{t_solar_1}", headers=headers2).status_code == 404

        # Alice saves Solar 1 -> suggestions should prioritize Solar 2 and exclude Solar 1
        act = client.post(
            f"/api/v1/tenders/{t_solar_1}/activity",
            headers=headers1,
            json={"action": "saved"},
        )
        assert act.status_code == 201

        suggestions = client.get("/api/v1/tenders/suggestions", headers=headers1).json()["items"]
        suggested_ids = [item["tender"]["id"] for item in suggestions]
        assert t_solar_1 not in suggested_ids
        assert suggested_ids[0] == t_solar_2
        assert "Ministry of Energy" in suggestions[0]["reason"]
        assert t_road in suggested_ids


def test_forgot_and_reset_password_flow() -> None:
    with _strict_client() as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "reset-user@example.com",
                "password": "InitialPassword123",
                "full_name": "Reset Tester",
            },
        )
        assert reg.status_code == 201
        old_refresh = reg.json()["refresh_token"]

        # Non-existent email returns 200 without leaking a token
        missing_res = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "nobody@example.com"},
        )
        assert missing_res.status_code == 200
        assert missing_res.json()["reset_token"] is None

        # Existing email receives single-use reset token in non-production test env
        forgot_res = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "reset-user@example.com"},
        )
        assert forgot_res.status_code == 200
        reset_token = forgot_res.json()["reset_token"]
        assert isinstance(reset_token, str) and len(reset_token) >= 32

        # Reset password succeeds
        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "UpdatedPassword456"},
        )
        assert reset_res.status_code == 200
        assert reset_res.json()["status"] == "ok"

        # Single-use token replay fails with 400
        replay_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "AnotherPassword789"},
        )
        assert replay_res.status_code == 400

        # Old refresh token was revoked during password reset
        revoked_refresh = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert revoked_refresh.status_code == 401

        # Old password rejected, new password accepted
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "reset-user@example.com", "password": "InitialPassword123"},
            ).status_code
            == 401
        )
        good_login = client.post(
            "/api/v1/auth/login",
            json={"email": "reset-user@example.com", "password": "UpdatedPassword456"},
        )
        assert good_login.status_code == 200
        assert good_login.json()["status"] == "otp_required"
