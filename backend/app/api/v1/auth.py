from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import get_app_settings, get_auth_repo, get_scoped_auth_repo
from app.core.auth import (
    AuthContext,
    create_access_token,
    get_auth_context,
    hash_password,
    verify_password,
)
from app.core.config import Settings
from app.domain.models import UserRecord
from app.repositories.auth_repo import AuthRepositoryProtocol, EmailAlreadyExistsError
from app.schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_out(user: UserRecord) -> UserOut:
    return UserOut(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> AuthTokenResponse:
    """Register a new user, create their isolated organization, and issue a JWT."""
    pw_hash = hash_password(payload.password)
    try:
        user = auth_repo.register_user_with_organization(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=pw_hash,
            organization_name=payload.organization_name,
        )
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    token, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        role=user.role,
        settings=settings,
    )
    return AuthTokenResponse(access_token=token, expires_in=expires_in, user=_to_user_out(user))


@router.post("/login", response_model=AuthTokenResponse)
def login_user(
    payload: LoginRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> AuthTokenResponse:
    """Authenticate email + password and issue an organization-scoped JWT."""
    user = auth_repo.get_user_by_email(payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    updated_user = auth_repo.record_login(user.organization_id, user.id)
    token, expires_in = create_access_token(
        user_id=updated_user.id,
        organization_id=updated_user.organization_id,
        email=updated_user.email,
        role=updated_user.role,
        settings=settings,
    )
    return AuthTokenResponse(
        access_token=token, expires_in=expires_in, user=_to_user_out(updated_user)
    )


@router.get("/me", response_model=UserOut)
def get_current_user(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    auth_repo: AuthRepositoryProtocol = Depends(get_scoped_auth_repo),  # noqa: B008
) -> UserOut:
    """Return the authenticated user's profile within their organization."""
    if auth.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user profile associated with current dev context.",
        )
    user = auth_repo.get_user_by_id(auth.organization_id, auth.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return _to_user_out(user)
