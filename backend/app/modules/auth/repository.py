import hmac
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.domain.models import EmailOtpChallengeRecord, UserRecord
from app.shared.database.base import set_organization_context
from app.shared.database.models import (
    ActivityLog,
    EmailOtpChallenge,
    Organization,
    PasswordResetToken,
    RefreshToken,
    User,
)


class EmailAlreadyExistsError(ValueError):
    """Raised when registering an email that already exists."""


class AuthRepositoryProtocol(Protocol):
    def register_user_with_organization(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        organization_name: str | None,
    ) -> UserRecord: ...

    def get_user_by_email(self, email: str) -> UserRecord | None: ...

    def get_user_by_id(self, organization_id: UUID, user_id: UUID) -> UserRecord | None: ...

    def record_login(self, organization_id: UUID, user_id: UUID) -> UserRecord: ...

    def update_profile(
        self,
        organization_id: UUID,
        user_id: UUID,
        *,
        full_name: str | None,
        phone_number: str | None,
        job_title: str | None,
        preferred_language: str | None,
        notification_preferences: dict[str, bool] | None,
    ) -> UserRecord: ...

    def create_refresh_token(
        self, *, user: UserRecord, token_hash: str, expires_at: datetime
    ) -> None: ...

    def rotate_refresh_token(
        self, *, token_hash: str, replacement_hash: str, replacement_expires_at: datetime
    ) -> UserRecord | None: ...

    def revoke_refresh_token(self, *, token_hash: str) -> None: ...

    def create_password_reset_token(
        self, *, email: str, token_hash: str, expires_at: datetime
    ) -> UserRecord | None: ...

    def reset_password_with_token(
        self, *, token_hash: str, new_password_hash: str
    ) -> UserRecord | None: ...

    def record_failed_login_attempt(
        self,
        user_id: UUID,
        *,
        max_attempts: int,
        lockout_minutes: int,
    ) -> UserRecord | None: ...

    def clear_login_failures(self, organization_id: UUID, user_id: UUID) -> None: ...

    def create_email_otp_challenge(
        self,
        *,
        user: UserRecord,
        otp_hash: str,
        expires_at: datetime,
    ) -> EmailOtpChallengeRecord: ...

    def verify_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        otp_hash: str,
        max_attempts: int,
        lockout_minutes: int,
    ) -> tuple[str, UserRecord | None, int | None, int | None]: ...

    def resend_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        new_otp_hash: str,
        expires_at: datetime,
        cooldown_seconds: int = 30,
    ) -> tuple[str, EmailOtpChallengeRecord | None, int | None]: ...


def _orm_to_user(user: User) -> UserRecord:
    return UserRecord(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        phone_number=user.phone_number,
        job_title=user.job_title,
        preferred_language=user.preferred_language,
        notification_preferences=dict(user.notification_preferences or {}),
        avatar_storage_path=user.avatar_storage_path,
        email_verified_at=user.email_verified_at,
        last_password_changed_at=user.last_password_changed_at,
        mfa_enabled=user.mfa_enabled,
        failed_login_attempts=user.failed_login_attempts,
        locked_until=user.locked_until,
        password_hash=user.password_hash,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class SqlAlchemyAuthRepository:
    """SQLAlchemy 2.0 ORM repository for organizations and users auth workflows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def register_user_with_organization(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        organization_name: str | None,
    ) -> UserRecord:
        existing = self._session.scalars(select(User).where(User.email == email)).first()
        if existing:
            raise EmailAlreadyExistsError("An account with this email already exists.")

        org_name = (organization_name or f"{full_name}'s Organization").strip()
        org = Organization(name=org_name)
        self._session.add(org)
        self._session.flush()
        set_organization_context(self._session, org.id)

        user = User(
            organization_id=org.id,
            email=email,
            full_name=full_name,
            password_hash=password_hash,
            role="admin",
            is_active=True,
        )
        self._session.add(user)
        self._session.flush()

        self._session.add(
            ActivityLog(
                organization_id=org.id,
                user_id=user.id,
                action="user.registered",
                entity_type="user",
                entity_id=user.id,
                details={"email": email, "role": "admin"},
            )
        )
        self._session.flush()
        self._session.refresh(user)
        return _orm_to_user(user)

    def get_user_by_email(self, email: str) -> UserRecord | None:
        user = self._session.scalars(select(User).where(User.email == email)).first()
        return _orm_to_user(user) if user else None

    def get_user_by_id(self, organization_id: UUID, user_id: UUID) -> UserRecord | None:
        user = self._session.scalars(
            select(User).where(User.organization_id == organization_id, User.id == user_id)
        ).first()
        return _orm_to_user(user) if user else None

    def record_login(self, organization_id: UUID, user_id: UUID) -> UserRecord:
        set_organization_context(self._session, organization_id)
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == organization_id, User.id == user_id)
            .with_for_update()
        ).first()
        if not user:
            raise LookupError("User not found.")

        now = datetime.now(UTC)
        user.last_login_at = now
        user.updated_at = now
        self._session.add(
            ActivityLog(
                organization_id=organization_id,
                user_id=user.id,
                action="user.logged_in",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
            )
        )
        self._session.flush()
        self._session.refresh(user)
        return _orm_to_user(user)

    def update_profile(
        self,
        organization_id: UUID,
        user_id: UUID,
        *,
        full_name: str | None,
        phone_number: str | None,
        job_title: str | None,
        preferred_language: str | None,
        notification_preferences: dict[str, bool] | None,
    ) -> UserRecord:
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == organization_id, User.id == user_id)
            .with_for_update()
        ).first()
        if not user:
            raise LookupError("User not found.")
        if full_name is not None:
            user.full_name = full_name.strip()
        if phone_number is not None:
            user.phone_number = phone_number.strip() or None
        if job_title is not None:
            user.job_title = job_title.strip() or None
        if preferred_language is not None:
            user.preferred_language = preferred_language.strip().lower()
        if notification_preferences is not None:
            user.notification_preferences = dict(notification_preferences)
        user.updated_at = datetime.now(UTC)
        self._session.flush()
        self._session.refresh(user)
        return _orm_to_user(user)

    def create_refresh_token(
        self, *, user: UserRecord, token_hash: str, expires_at: datetime
    ) -> None:
        self._session.add(
            RefreshToken(
                organization_id=user.organization_id,
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )
        self._session.flush()

    def rotate_refresh_token(
        self,
        *,
        token_hash: str,
        replacement_hash: str,
        replacement_expires_at: datetime,
    ) -> UserRecord | None:
        row = self._session.scalars(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        ).first()
        now = datetime.now(UTC)
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            return None
        user = self._session.get(User, row.user_id)
        if user is None or not user.is_active:
            return None
        row.revoked_at = now
        self._session.add(
            RefreshToken(
                organization_id=row.organization_id,
                user_id=row.user_id,
                token_hash=replacement_hash,
                expires_at=replacement_expires_at,
            )
        )
        self._session.flush()
        return _orm_to_user(user)

    def revoke_refresh_token(self, *, token_hash: str) -> None:
        row = self._session.scalars(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        ).first()
        if row is not None and row.revoked_at is None:
            row.revoked_at = datetime.now(UTC)
            self._session.flush()

    def create_password_reset_token(
        self, *, email: str, token_hash: str, expires_at: datetime
    ) -> UserRecord | None:
        user = self._session.scalars(select(User).where(User.email == email)).first()
        if user is None or not user.is_active:
            return None
        set_organization_context(self._session, user.organization_id)
        self._session.add(
            PasswordResetToken(
                organization_id=user.organization_id,
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )
        self._session.add(
            ActivityLog(
                organization_id=user.organization_id,
                user_id=user.id,
                action="user.password_reset_requested",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
            )
        )
        self._session.flush()
        return _orm_to_user(user)

    def reset_password_with_token(
        self, *, token_hash: str, new_password_hash: str
    ) -> UserRecord | None:
        row = self._session.scalars(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .with_for_update()
        ).first()
        now = datetime.now(UTC)
        if row is None or row.used_at is not None or row.expires_at <= now:
            return None
        set_organization_context(self._session, row.organization_id)
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == row.organization_id, User.id == row.user_id)
            .with_for_update()
        ).first()
        if user is None or not user.is_active:
            return None

        user.password_hash = new_password_hash
        user.last_password_changed_at = now
        user.updated_at = now
        row.used_at = now

        # Revoke existing refresh tokens after password reset
        self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self._session.add(
            ActivityLog(
                organization_id=user.organization_id,
                user_id=user.id,
                action="user.password_reset_completed",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
            )
        )
        self._session.flush()
        self._session.refresh(user)
        return _orm_to_user(user)

    def record_failed_login_attempt(
        self,
        user_id: UUID,
        *,
        max_attempts: int,
        lockout_minutes: int,
    ) -> UserRecord | None:
        user = self._session.scalars(
            select(User).where(User.id == user_id).with_for_update()
        ).first()
        if user is None:
            return None
        set_organization_context(self._session, user.organization_id)
        now = datetime.now(UTC)
        if user.locked_until is not None and user.locked_until <= now:
            user.failed_login_attempts = 0
            user.locked_until = None

        user.failed_login_attempts += 1
        locked_now = False
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = now + timedelta(minutes=lockout_minutes)
            locked_now = True
        user.updated_at = now
        self._session.add(
            ActivityLog(
                organization_id=user.organization_id,
                user_id=user.id,
                action="user.login_locked" if locked_now else "user.login_failed",
                entity_type="user",
                entity_id=user.id,
                details={
                    "failed_attempts": user.failed_login_attempts,
                    "locked_until": user.locked_until.isoformat() if user.locked_until else None,
                },
            )
        )
        self._session.flush()
        self._session.refresh(user)
        return _orm_to_user(user)

    def clear_login_failures(self, organization_id: UUID, user_id: UUID) -> None:
        set_organization_context(self._session, organization_id)
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == organization_id, User.id == user_id)
            .with_for_update()
        ).first()
        if user is None:
            return
        user.failed_login_attempts = 0
        user.locked_until = None
        user.updated_at = datetime.now(UTC)
        self._session.flush()

    def create_email_otp_challenge(
        self,
        *,
        user: UserRecord,
        otp_hash: str,
        expires_at: datetime,
    ) -> EmailOtpChallengeRecord:
        set_organization_context(self._session, user.organization_id)
        now = datetime.now(UTC)
        self._session.execute(
            update(EmailOtpChallenge)
            .where(
                EmailOtpChallenge.user_id == user.id,
                EmailOtpChallenge.used_at.is_(None),
            )
            .values(used_at=now)
        )
        challenge = EmailOtpChallenge(
            organization_id=user.organization_id,
            user_id=user.id,
            otp_hash=otp_hash,
            purpose="login",
            attempt_count=0,
            expires_at=expires_at,
        )
        self._session.add(challenge)
        self._session.add(
            ActivityLog(
                organization_id=user.organization_id,
                user_id=user.id,
                action="user.otp_sent",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
            )
        )
        self._session.flush()
        self._session.refresh(challenge)
        return EmailOtpChallengeRecord(
            id=challenge.id,
            organization_id=challenge.organization_id,
            user_id=challenge.user_id,
            email=user.email,
            full_name=user.full_name,
            expires_at=challenge.expires_at,
            attempt_count=challenge.attempt_count,
            created_at=challenge.created_at,
        )

    def verify_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        otp_hash: str,
        max_attempts: int,
        lockout_minutes: int,
    ) -> tuple[str, UserRecord | None, int | None, int | None]:
        row = self._session.scalars(
            select(EmailOtpChallenge).where(EmailOtpChallenge.id == challenge_id).with_for_update()
        ).first()
        now = datetime.now(UTC)
        if row is None or row.used_at is not None or row.expires_at <= now:
            return "expired_or_missing", None, None, None

        set_organization_context(self._session, row.organization_id)
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == row.organization_id, User.id == row.user_id)
            .with_for_update()
        ).first()
        if user is None or not user.is_active:
            return "expired_or_missing", None, None, None

        if user.locked_until is not None and user.locked_until > now:
            retry_sec = max(1, int((user.locked_until - now).total_seconds()))
            return "locked", None, retry_sec, 0

        if user.locked_until is not None and user.locked_until <= now:
            user.failed_login_attempts = 0
            user.locked_until = None

        if not hmac.compare_digest(row.otp_hash, otp_hash):
            row.attempt_count += 1
            user.failed_login_attempts += 1
            user.updated_at = now
            if user.failed_login_attempts >= max_attempts or row.attempt_count >= max_attempts:
                user.locked_until = now + timedelta(minutes=lockout_minutes)
                row.used_at = now
                self._session.add(
                    ActivityLog(
                        organization_id=user.organization_id,
                        user_id=user.id,
                        action="user.login_locked",
                        entity_type="user",
                        entity_id=user.id,
                        details={"reason": "otp_failed"},
                    )
                )
                self._session.flush()
                return "locked", None, lockout_minutes * 60, 0

            remaining = max(0, max_attempts - max(user.failed_login_attempts, row.attempt_count))
            self._session.flush()
            return "invalid_otp", None, None, remaining

        row.used_at = now
        user.failed_login_attempts = 0
        user.locked_until = None
        user.email_verified_at = user.email_verified_at or now
        user.last_login_at = now
        user.updated_at = now
        self._session.add(
            ActivityLog(
                organization_id=user.organization_id,
                user_id=user.id,
                action="user.logged_in",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email, "method": "email_otp"},
            )
        )
        self._session.flush()
        self._session.refresh(user)
        return "verified", _orm_to_user(user), None, None

    def resend_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        new_otp_hash: str,
        expires_at: datetime,
        cooldown_seconds: int = 30,
    ) -> tuple[str, EmailOtpChallengeRecord | None, int | None]:
        row = self._session.scalars(
            select(EmailOtpChallenge).where(EmailOtpChallenge.id == challenge_id).with_for_update()
        ).first()
        now = datetime.now(UTC)
        if row is None or row.used_at is not None or row.expires_at <= now:
            return "not_found", None, None

        set_organization_context(self._session, row.organization_id)
        user = self._session.scalars(
            select(User)
            .where(User.organization_id == row.organization_id, User.id == row.user_id)
            .with_for_update()
        ).first()
        if user is None or not user.is_active:
            return "not_found", None, None

        if user.locked_until is not None and user.locked_until > now:
            retry_sec = max(1, int((user.locked_until - now).total_seconds()))
            return "locked", None, retry_sec

        elapsed = (now - row.created_at).total_seconds() if row.created_at else cooldown_seconds
        if elapsed < cooldown_seconds:
            return "cooldown", None, max(1, int(cooldown_seconds - elapsed))

        row.used_at = now
        created = self.create_email_otp_challenge(
            user=_orm_to_user(user),
            otp_hash=new_otp_hash,
            expires_at=expires_at,
        )
        return "ok", created, None
