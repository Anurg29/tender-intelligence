import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import Settings, get_settings

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Authenticated organization and user context resolved server-side."""

    organization_id: UUID
    actor_id: str
    user_id: UUID | None = None
    role: str = "member"


def hash_password(password: str) -> str:
    """Hash password with per-user random salt using stdlib scrypt."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify plaintext password against stored scrypt hash in constant time."""
    try:
        scheme, n_str, r_str, p_str, salt_hex, expected_hex = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(bytes.fromhex(expected_hex)),
        )
        return hmac.compare_digest(derived, bytes.fromhex(expected_hex))
    except (ValueError, TypeError):
        return False


def create_access_token(
    *,
    user_id: UUID,
    organization_id: UUID,
    email: str,
    role: str,
    settings: Settings,
) -> tuple[str, int]:
    """Create an HS256 JWT containing organization_id and sub claims compatible with RLS."""
    secret = settings.require_jwt_secret()
    expires_seconds = settings.jwt_expire_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "email": email,
        "organization_id": str(organization_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
        "jti": str(uuid4()),
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    return token, expires_seconds


def create_refresh_token() -> tuple[str, str]:
    """Return an opaque bearer secret and its one-way SHA-256 lookup value."""
    raw = secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _extract_organization_id(claims: dict[str, Any]) -> UUID:
    app_meta = claims.get("app_metadata") or {}
    raw_org = (
        claims.get("organization_id")
        or claims.get("tenant_id")
        or app_meta.get("organization_id")
        or app_meta.get("tenant_id")
    )
    if not raw_org:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="JWT token missing organization_id claim.",
        )
    try:
        return UUID(str(raw_org))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid organization_id claim in token.",
        ) from exc


def _parse_optional_uuid(raw: object) -> UUID | None:
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        return None


def _decode_jwt(token: str, settings: Settings) -> AuthContext:
    if not settings.supabase_jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT verification is not configured on this server.",
        )
    try:
        claims = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token.",
        ) from exc

    organization_id = _extract_organization_id(claims)
    actor_id = str(claims.get("sub") or claims.get("email") or "unknown")
    user_id = _parse_optional_uuid(claims.get("sub"))
    role = str(claims.get("role") or "authenticated")
    return AuthContext(
        organization_id=organization_id,
        actor_id=actor_id,
        user_id=user_id,
        role=role,
    )


def _resolve_request_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def get_auth_context(
    authorization: str | None = Header(default=None),
    x_dev_org_id: str | None = Header(default=None),
    x_dev_tenant_id: str | None = Header(default=None),
    x_dev_user_id: str | None = Header(default=None),
    x_dev_actor_id: str | None = Header(default=None),
    settings: Settings = Depends(_resolve_request_settings),  # noqa: B008
) -> AuthContext:
    """Resolve authenticated organization context; never trust client IDs without auth."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        return _decode_jwt(token, settings)

    if settings.app_env in ("development", "test") and settings.allow_dev_auth_bypass:
        org_id = settings.dev_default_org_id
        raw_org = x_dev_org_id or x_dev_tenant_id
        if raw_org:
            try:
                org_id = UUID(raw_org)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid X-Dev-Org-Id header.",
                ) from exc
        user_id = _parse_optional_uuid(x_dev_user_id)
        actor_id = x_dev_actor_id or (str(user_id) if user_id else settings.dev_default_actor_id)
        return AuthContext(
            organization_id=org_id,
            actor_id=actor_id,
            user_id=user_id,
            role="dev_operator",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )
