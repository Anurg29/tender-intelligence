from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import set_organization_context
from app.db.models import ActivityLog, Organization, User
from app.domain.models import UserRecord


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


def _orm_to_user(user: User) -> UserRecord:
    return UserRecord(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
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
