from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
import respx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.shared.email.resend_client import ResendEmailService
from tests.conftest import InMemoryAuthRepository, InMemoryOrgRepository


def _build_otp_app(
    tmp_path: Path, *, resend_key: str = ""
) -> tuple[TestClient, InMemoryAuthRepository]:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="otp-lockout-test-jwt-secret-min-32-chars",
        local_storage_dir=str(tmp_path / "storage"),
        resend_api="",
        resend_api_key=resend_key,
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    return TestClient(app), auth_repo


def test_three_failed_passwords_trigger_15_minute_lockout(tmp_path: Path) -> None:
    client, auth_repo = _build_otp_app(tmp_path)
    with client:
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "locktest@example.com",
                "password": "StrongPassword123",
                "full_name": "Lock Tester",
            },
        )
        for idx in range(2):
            r = client.post(
                "/api/v1/auth/login",
                json={"email": "locktest@example.com", "password": f"Wrong{idx}"},
            )
            assert r.status_code == 401
            assert "attempt(s) remaining" in r.json()["detail"]

        # 3rd failed password triggers 423 Locked with 15-min Retry-After
        r3 = client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "Wrong3"},
        )
        assert r3.status_code == 423
        assert int(r3.headers["Retry-After"]) >= 850

        # Even valid password stays locked until 15-min expires
        r4 = client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "StrongPassword123"},
        )
        assert r4.status_code == 423

        # Fast-forward lockout expiry -> user can log in + verify OTP
        user = auth_repo.get_user_by_email("locktest@example.com")
        assert user is not None
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        ok_login = client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "StrongPassword123"},
        )
        assert ok_login.status_code == 200
        assert ok_login.json()["status"] == "otp_required"


@respx.mock
def test_resend_email_otp_delivery_wrong_otp_lockout_and_session_expiry(tmp_path: Path) -> None:
    resend_route = respx.post("https://api.resend.com/emails").mock(
        return_value=httpx.Response(200, json={"id": "email_123"})
    )
    client, auth_repo = _build_otp_app(tmp_path, resend_key="re_test_123")
    client.app.state.email_service = ResendEmailService(  # type: ignore[attr-defined]
        api_key="re_test_123",
        from_email="Tender Intelligence <onboarding@resend.dev>",
    )

    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "anuragrokade9@gmail.com",
                "password": "StrongPassword123",
                "full_name": "Anurag Rokade",
            },
        )
        assert reg.status_code == 201
        refresh_tok = reg.json()["refresh_token"]

        # Simulate expired session refresh failure -> user logs in again -> Resend OTP sent
        for k, v in list(auth_repo.refresh_tokens.items()):
            auth_repo.refresh_tokens[k] = (v[0], datetime.now(UTC) - timedelta(minutes=1), False)
        expired = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_tok})
        assert expired.status_code == 401

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "anuragrokade9@gmail.com", "password": "StrongPassword123"},
        )
        assert login.status_code == 200
        data = login.json()
        assert data["status"] == "otp_required"
        assert data["dev_otp"] is None
        assert resend_route.called
        sent_payload = resend_route.calls[0].request.content.decode("utf-8")
        assert "anuragrokade9@gmail.com" in sent_payload

        # Resend cooldown blocks immediate retry with 429
        cooldown = client.post(
            "/api/v1/auth/resend-otp",
            json={"challenge_id": data["challenge_id"]},
        )
        assert cooldown.status_code == 429

        # Backdate challenge created_at to test resend + 3 wrong OTP lockout
        cid = UUID(data["challenge_id"])
        auth_repo.otp_challenges[cid]["created_at"] = datetime.now(UTC) - timedelta(seconds=31)
        resent = client.post("/api/v1/auth/resend-otp", json={"challenge_id": str(cid)})
        assert resent.status_code == 200
        new_cid = resent.json()["challenge_id"]

        for _ in range(2):
            bad_otp = client.post(
                "/api/v1/auth/verify-otp",
                json={"challenge_id": new_cid, "otp_code": "000000"},
            )
            assert bad_otp.status_code == 401

        locked_otp = client.post(
            "/api/v1/auth/verify-otp",
            json={"challenge_id": new_cid, "otp_code": "000000"},
        )
        assert locked_otp.status_code == 423
        assert int(locked_otp.headers["Retry-After"]) >= 850
