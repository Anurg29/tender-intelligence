from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.connectors.base import SafeHttpClient
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings, get_settings
from app.db.base import set_organization_context
from app.repositories.auth_repo import AuthRepositoryProtocol, SqlAlchemyAuthRepository
from app.repositories.category_repo import CategoryRepositoryProtocol, SqlAlchemyCategoryRepository
from app.repositories.ingestion_repo import (
    IngestionRepositoryProtocol,
    SqlAlchemyIngestionRepository,
)
from app.repositories.org_repo import OrganizationRepositoryProtocol, SqlAlchemyOrgRepository
from app.repositories.reporting_repo import (
    ReportingRepositoryProtocol,
    SqlAlchemyReportingRepository,
)
from app.repositories.tender_repo import SqlAlchemyTenderRepository, TenderRepositoryProtocol
from app.repositories.website_repo import SqlAlchemyWebsiteRepository, WebsiteRepositoryProtocol
from app.workers.sync_service import EmbedFn


def get_app_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def get_db_engine(request: Request) -> Engine | None:
    return getattr(request.app.state, "db_engine", None)


def get_public_db_session(request: Request) -> Iterator[Session | None]:
    """Transactional session without pre-bound organization context (for login/register)."""
    session_factory: sessionmaker[Session] | None = getattr(
        request.app.state, "session_factory", None
    )
    if session_factory is None:
        yield None
        return

    with session_factory() as session:
        with session.begin():
            yield session


def get_db_session(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
) -> Iterator[Session | None]:
    """Transactional session bound to the authenticated organization_id for RLS."""
    session_factory: sessionmaker[Session] | None = getattr(
        request.app.state, "session_factory", None
    )
    if session_factory is None:
        yield None
        return

    with session_factory() as session:
        with session.begin():
            set_organization_context(session, auth.organization_id)
            yield session


def get_auth_repo(
    request: Request,
    session: Session | None = Depends(get_public_db_session),  # noqa: B008
) -> AuthRepositoryProtocol:
    override = getattr(request.app.state, "auth_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyAuthRepository(session)


def get_scoped_auth_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> AuthRepositoryProtocol:
    override = getattr(request.app.state, "auth_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyAuthRepository(session)


def get_tender_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> TenderRepositoryProtocol:
    override = getattr(request.app.state, "tender_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyTenderRepository(session)


def get_ingestion_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> IngestionRepositoryProtocol:
    override = getattr(request.app.state, "ingestion_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyIngestionRepository(session)


def get_reporting_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> ReportingRepositoryProtocol:
    override = getattr(request.app.state, "reporting_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyReportingRepository(session)


def get_website_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> WebsiteRepositoryProtocol:
    override = getattr(request.app.state, "website_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyWebsiteRepository(session)


def get_org_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> OrganizationRepositoryProtocol:
    override = getattr(request.app.state, "org_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyOrgRepository(session)


def get_category_repo(
    request: Request,
    session: Session | None = Depends(get_public_db_session),  # noqa: B008
) -> CategoryRepositoryProtocol:
    override = getattr(request.app.state, "category_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyCategoryRepository(session)


def get_scoped_category_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> CategoryRepositoryProtocol:
    override = getattr(request.app.state, "category_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyCategoryRepository(session)


def get_optional_category_repo(
    request: Request,
    session: Session | None = Depends(get_public_db_session),  # noqa: B008
) -> CategoryRepositoryProtocol | None:
    override = getattr(request.app.state, "category_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        return None
    return SqlAlchemyCategoryRepository(session)


def get_embed_fn(request: Request) -> EmbedFn | None:
    return getattr(request.app.state, "embed_fn", None)


def get_http_client(request: Request) -> SafeHttpClient:
    client = getattr(request.app.state, "http_client", None)
    if client is not None:
        return client  # type: ignore[no-any-return]
    settings: Settings = get_app_settings(request)
    created = SafeHttpClient(
        timeout_seconds=settings.crawl_timeout_seconds,
        max_bytes=settings.crawl_max_response_bytes,
        user_agent=settings.crawl_user_agent,
    )
    request.app.state.http_client = created
    return created
