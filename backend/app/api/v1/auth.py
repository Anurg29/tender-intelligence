from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import get_app_settings, get_auth_repo, get_scoped_auth_repo
from app.core.auth import (
    AuthContext,
    create_access_token,
    create_refresh_token,
    get_auth_context,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.config import Settings
from app.domain.models import UserRecord
from app.repositories.auth_repo import AuthRepositoryProtocol, EmailAlreadyExistsError
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    UserOut,
    UserProfileUpdate,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_out(user: UserRecord) -> UserOut:
    return UserOut(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        phone_number=user.phone_number,
        job_title=user.job_title,
        preferred_language=user.preferred_language,
        notification_preferences=user.notification_preferences,
        avatar_storage_path=user.avatar_storage_path,
        email_verified_at=user.email_verified_at,
        mfa_enabled=user.mfa_enabled,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _issue_token_pair(
    *, user: UserRecord, auth_repo: AuthRepositoryProtocol, settings: Settings
) -> AuthTokenResponse:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        role=user.role,
        settings=settings,
    )
    refresh_token, refresh_hash = create_refresh_token()
    auth_repo.create_refresh_token(
        user=user,
        token_hash=refresh_hash,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    )
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=refresh_token,
        user=_to_user_out(user),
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

    return _issue_token_pair(user=user, auth_repo=auth_repo, settings=settings)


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
    return _issue_token_pair(user=updated_user, auth_repo=auth_repo, settings=settings)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> AuthTokenResponse:
    """Rotate a one-time refresh secret and issue a short-lived access JWT."""
    replacement, replacement_hash = create_refresh_token()
    user = auth_repo.rotate_refresh_token(
        token_hash=hash_refresh_token(payload.refresh_token),
        replacement_hash=replacement_hash,
        replacement_expires_at=(
            datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
        ),
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token."
        )
    access_token, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        role=user.role,
        settings=settings,
    )
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=replacement,
        user=_to_user_out(user),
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


@router.patch("/me", response_model=UserOut)
def update_current_user(
    payload: UserProfileUpdate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    auth_repo: AuthRepositoryProtocol = Depends(get_scoped_auth_repo),  # noqa: B008
) -> UserOut:
    if auth.user_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found.")
    try:
        user = auth_repo.update_profile(
            auth.organization_id,
            auth.user_id,
            full_name=payload.full_name,
            phone_number=payload.phone_number,
            job_title=payload.job_title,
            preferred_language=payload.preferred_language,
            notification_preferences=payload.notification_preferences,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_user_out(user)
