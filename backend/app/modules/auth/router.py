import math
import secrets
from datetime import UTC, datetime, timedelta
from typing import NoReturn
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.v1.deps import (
    get_app_settings,
    get_auth_repo,
    get_email_service,
    get_embed_fn,
    get_public_db_session,
    get_scoped_auth_repo,
)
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
from app.core.rate_limit import rate_limit
from app.domain.models import UserRecord
from app.infrastructure.ai.embeddings import EmbedFn
from app.modules.alerts.workflow_repository import SqlAlchemyWorkflowRepository
from app.modules.auth.repository import (
    AuthRepositoryProtocol,
    EmailAlreadyExistsError,
    SqlAlchemyAuthRepository,
)
from app.modules.auth.schemas import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginOtpChallengeResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResendOtpRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    UserOut,
    UserProfileUpdate,
    VerifyOtpRequest,
)
from app.modules.documents.repository import SqlAlchemyDocumentRepository
from app.modules.organizations.repository import SqlAlchemyOrgRepository
from app.modules.tenders.demo_seed import seed_demo_contractor_workspace
from app.modules.tenders.repository import SqlAlchemyTenderRepository
from app.modules.websites.ingestion_repository import SqlAlchemyIngestionRepository
from app.shared.database.base import set_organization_context
from app.shared.email.resend_client import (
    EmailDeliveryError,
    EmailServiceProtocol,
    NoOpEmailService,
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


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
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


@router.post("/demo", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def start_demo_sandbox(
    request: Request,
    session: Session | None = Depends(get_public_db_session),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn = Depends(get_embed_fn),  # noqa: B008
) -> AuthTokenResponse:
    """Provision an isolated Vidarbha Civil Works demo workspace with sample NIT + Corrigendum."""
    auth_repo_override = getattr(request.app.state, "auth_repo", None)
    if auth_repo_override is not None:
        auth_repo: AuthRepositoryProtocol = auth_repo_override
    elif session is not None:
        auth_repo = SqlAlchemyAuthRepository(session)
    else:
        raise RuntimeError("Database session is not initialized.")

    demo_tag = uuid4().hex[:8]
    user = auth_repo.register_user_with_organization(
        email=f"demo-{demo_tag}@vidarbha-civil.example.com",
        full_name="Prakash Deshmukh (Demo)",
        password_hash=hash_password(f"DemoPass-{demo_tag}-!9"),
        organization_name=f"Vidarbha Civil Works ({demo_tag})",
    )
    if session is not None:
        set_organization_context(session, user.organization_id)

    org_repo = getattr(request.app.state, "org_repo", None) or SqlAlchemyOrgRepository(
        session  # type: ignore[arg-type]
    )
    tender_repo = getattr(request.app.state, "tender_repo", None) or SqlAlchemyTenderRepository(
        session  # type: ignore[arg-type]
    )
    doc_repo = getattr(request.app.state, "document_repo", None) or SqlAlchemyDocumentRepository(
        session  # type: ignore[arg-type]
    )
    workflow_repo = (
        getattr(request.app.state, "workflow_repo", None) or SqlAlchemyWorkflowRepository(session)  # type: ignore[arg-type]
    )
    ingestion_repo = (
        getattr(request.app.state, "ingestion_repo", None) or SqlAlchemyIngestionRepository(session)  # type: ignore[arg-type]
    )

    seed_demo_contractor_workspace(
        organization_id=user.organization_id,
        user_id=user.id,
        org_repo=org_repo,
        tender_repo=tender_repo,
        doc_repo=doc_repo,
        workflow_repo=workflow_repo,
        ingestion_repo=ingestion_repo,
        embed_fn=embed_fn,
    )
    return _issue_token_pair(user=user, auth_repo=auth_repo, settings=settings)


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = f"{local[:1]}***"
    else:
        masked_local = f"{local[0]}***{local[-1]}"
    return f"{masked_local}@{domain}" if domain else masked_local


def _raise_locked(retry_after_seconds: int) -> NoReturn:
    mins = max(1, math.ceil(retry_after_seconds / 60))
    raise HTTPException(
        status_code=status.HTTP_423_LOCKED,
        detail=(
            f"Account temporarily locked after failed attempts. "
            f"Try again in {mins} minute(s) ({retry_after_seconds}s)."
        ),
        headers={"Retry-After": str(retry_after_seconds)},
    )


def _generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


@router.post(
    "/login",
    response_model=AuthTokenResponse | LoginOtpChallengeResponse,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
def login_user(
    payload: LoginRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    email_service: EmailServiceProtocol = Depends(get_email_service),  # noqa: B008
) -> AuthTokenResponse | LoginOtpChallengeResponse:
    """Authenticate password with 3-attempt / 15-min lockout, then issue Resend email OTP."""
    now = datetime.now(UTC)
    user = auth_repo.get_user_by_email(payload.email)
    if user is not None and user.locked_until is not None and user.locked_until > now:
        retry_after = max(1, math.ceil((user.locked_until - now).total_seconds()))
        _raise_locked(retry_after)

    if not user or not verify_password(payload.password, user.password_hash):
        if user is not None:
            updated = auth_repo.record_failed_login_attempt(
                user.id,
                max_attempts=settings.auth_max_failed_attempts,
                lockout_minutes=settings.auth_lockout_minutes,
            )
            if (
                updated is not None
                and updated.locked_until is not None
                and updated.locked_until > now
            ):
                retry_after = max(1, math.ceil((updated.locked_until - now).total_seconds()))
                _raise_locked(retry_after)
            remaining = (
                max(1, settings.auth_max_failed_attempts - updated.failed_login_attempts)
                if updated is not None
                else 1
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=(
                    f"Invalid email or password. {remaining} attempt(s) remaining "
                    f"before {settings.auth_lockout_minutes}-minute lockout."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    if not settings.auth_login_otp_required:
        auth_repo.clear_login_failures(user.organization_id, user.id)
        updated_user = auth_repo.record_login(user.organization_id, user.id)
        return _issue_token_pair(user=updated_user, auth_repo=auth_repo, settings=settings)

    otp_code = _generate_otp_code()
    challenge = auth_repo.create_email_otp_challenge(
        user=user,
        otp_hash=hash_refresh_token(otp_code),
        expires_at=now + timedelta(minutes=settings.auth_otp_expire_minutes),
    )
    try:
        email_service.send_login_otp(
            to_email=user.email,
            full_name=user.full_name,
            otp_code=otp_code,
            expires_in_minutes=settings.auth_otp_expire_minutes,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to send login OTP email: {exc}",
        ) from exc

    dev_otp = (
        otp_code
        if isinstance(email_service, NoOpEmailService) and settings.app_env.lower() != "production"
        else None
    )
    return LoginOtpChallengeResponse(
        challenge_id=challenge.id,
        masked_email=_mask_email(user.email),
        expires_in_minutes=settings.auth_otp_expire_minutes,
        message=f"A 6-digit verification code was sent to {_mask_email(user.email)}.",
        dev_otp=dev_otp,
    )


@router.post(
    "/verify-otp",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
def verify_login_otp(
    payload: VerifyOtpRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> AuthTokenResponse:
    """Verify the 6-digit email OTP (3 failures lock account for 15 min) and issue JWT."""
    outcome, user, retry_after, remaining = auth_repo.verify_email_otp_challenge(
        challenge_id=payload.challenge_id,
        otp_hash=hash_refresh_token(payload.otp_code),
        max_attempts=settings.auth_max_failed_attempts,
        lockout_minutes=settings.auth_lockout_minutes,
    )
    if outcome == "locked":
        _raise_locked(retry_after or settings.auth_lockout_minutes * 60)
    if outcome == "invalid_otp":
        rem = remaining if remaining is not None else 1
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                f"Invalid verification code. {rem} attempt(s) remaining "
                f"before {settings.auth_lockout_minutes}-minute lockout."
            ),
        )
    if outcome != "verified" or user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP challenge. Please sign in again.",
        )
    return _issue_token_pair(user=user, auth_repo=auth_repo, settings=settings)


@router.post(
    "/resend-otp",
    response_model=LoginOtpChallengeResponse,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
def resend_login_otp(
    payload: ResendOtpRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    email_service: EmailServiceProtocol = Depends(get_email_service),  # noqa: B008
) -> LoginOtpChallengeResponse:
    """Resend a fresh 6-digit login OTP after a 30-second cooldown."""
    otp_code = _generate_otp_code()
    outcome, challenge, wait_sec = auth_repo.resend_email_otp_challenge(
        challenge_id=payload.challenge_id,
        new_otp_hash=hash_refresh_token(otp_code),
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.auth_otp_expire_minutes),
    )
    if outcome == "locked":
        _raise_locked(wait_sec or settings.auth_lockout_minutes * 60)
    if outcome == "cooldown":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_sec or 30}s before requesting another OTP.",
            headers={"Retry-After": str(wait_sec or 30)},
        )
    if outcome != "ok" or challenge is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP session expired or invalid. Please sign in again.",
        )
    try:
        email_service.send_login_otp(
            to_email=challenge.email,
            full_name=challenge.full_name,
            otp_code=otp_code,
            expires_in_minutes=settings.auth_otp_expire_minutes,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to resend login OTP email: {exc}",
        ) from exc

    dev_otp = (
        otp_code
        if isinstance(email_service, NoOpEmailService) and settings.app_env.lower() != "production"
        else None
    )
    return LoginOtpChallengeResponse(
        challenge_id=challenge.id,
        masked_email=_mask_email(challenge.email),
        expires_in_minutes=settings.auth_otp_expire_minutes,
        message=f"A new 6-digit verification code was sent to {_mask_email(challenge.email)}.",
        dev_otp=dev_otp,
    )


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


@router.post("/logout")
def logout_user(
    payload: RefreshTokenRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
) -> dict[str, str]:
    """Revoke the provided refresh token server-side."""
    if payload.refresh_token:
        auth_repo.revoke_refresh_token(token_hash=hash_refresh_token(payload.refresh_token))
    return {"status": "ok"}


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


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    email_service: EmailServiceProtocol = Depends(get_email_service),  # noqa: B008
) -> ForgotPasswordResponse:
    """Issue a single-use 30-minute password reset token and email it via Resend."""
    raw_token, token_hash = create_refresh_token()
    expires_in_minutes = 30
    matched_user = auth_repo.create_password_reset_token(
        email=payload.email,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=expires_in_minutes),
    )
    if matched_user is not None:
        try:
            email_service.send_password_reset(
                to_email=matched_user.email,
                full_name=matched_user.full_name,
                reset_token=raw_token,
                expires_in_minutes=expires_in_minutes,
            )
        except EmailDeliveryError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to send password reset email: {exc}",
            ) from exc
    exposed_token = (
        raw_token if matched_user is not None and settings.app_env.lower() != "production" else None
    )
    return ForgotPasswordResponse(
        status="ok",
        message="If an account matches that email, password reset instructions have been issued.",
        reset_token=exposed_token,
        expires_in_minutes=expires_in_minutes,
    )


@router.post(
    "/reset-password",
    response_model=ResetPasswordResponse,
    dependencies=[Depends(rate_limit("auth_write", capacity=10, refill_per_minute=15))],
)
def reset_password(
    payload: ResetPasswordRequest,
    auth_repo: AuthRepositoryProtocol = Depends(get_auth_repo),  # noqa: B008
) -> ResetPasswordResponse:
    """Reset a user's password using a valid single-use reset token and revoke refresh tokens."""
    updated_user = auth_repo.reset_password_with_token(
        token_hash=hash_refresh_token(payload.token),
        new_password_hash=hash_password(payload.new_password),
    )
    if updated_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, expired, or already used password reset token.",
        )
    return ResetPasswordResponse(
        status="ok",
        message="Password has been reset successfully. You can now log in with your new password.",
    )
