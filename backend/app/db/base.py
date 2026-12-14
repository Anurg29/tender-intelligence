from uuid import UUID

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy 2.0 ORM models."""


def create_db_engine(sqlalchemy_url: str) -> Engine:
    """Create SQLAlchemy Engine with pre-ping health checks."""
    return create_engine(
        sqlalchemy_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create session factory with explicit commit control."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_organization_context(session: Session, organization_id: UUID) -> None:
    """Bind verified organization_id to current transaction for PostgreSQL RLS."""
    session.execute(
        text("SELECT set_config('request.jwt.claim.organization_id', :org_id, true)"),
        {"org_id": str(organization_id)},
    )
