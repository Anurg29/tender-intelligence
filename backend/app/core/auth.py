from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import Settings, get_settings


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Authenticated tenant and actor context resolved server-side."""

    tenant_id: UUID
    actor_id: str
    role: str = "member"


def _extract_tenant_id(claims: dict[str, Any]) -> UUID:
    raw_tenant = claims.get("tenant_id") or (claims.get("app_metadata") or {}).get("tenant_id")
    if not raw_tenant:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="JWT token missing tenant_id claim.",
        )
    try:
        return UUID(str(raw_tenant))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid tenant_id claim in token.",
        ) from exc


def _decode_supabase_jwt(token: str, settings: Settings) -> AuthContext:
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

    tenant_id = _extract_tenant_id(claims)
    actor_id = str(claims.get("sub") or claims.get("email") or "unknown")
    role = str(claims.get("role") or "authenticated")
    return AuthContext(tenant_id=tenant_id, actor_id=actor_id, role=role)


def _resolve_request_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def get_auth_context(
    authorization: str | None = Header(default=None),
    x_dev_tenant_id: str | None = Header(default=None),
    x_dev_actor_id: str | None = Header(default=None),
    settings: Settings = Depends(_resolve_request_settings),  # noqa: B008
) -> AuthContext:
    """Resolve authenticated tenant context; never trust a client-supplied tenant without auth."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        return _decode_supabase_jwt(token, settings)

    if settings.app_env in ("development", "test") and settings.allow_dev_auth_bypass:
        tenant_id = settings.dev_default_tenant_id
        if x_dev_tenant_id:
            try:
                tenant_id = UUID(x_dev_tenant_id)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid X-Dev-Tenant-Id header.",
                ) from exc
        actor_id = x_dev_actor_id or settings.dev_default_actor_id
        return AuthContext(tenant_id=tenant_id, actor_id=actor_id, role="dev_operator")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )
