from collections.abc import Callable, Iterator
from pathlib import Path

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings, get_settings
from app.infrastructure.ai.embeddings import (
    EmbedFn,
    resolve_passage_embedder,
    resolve_query_embedder,
)
from app.infrastructure.queue.job_repository import JobRepositoryProtocol, SqlAlchemyJobRepository
from app.modules.alerts.workflow_repository import (
    SqlAlchemyWorkflowRepository,
    WorkflowRepositoryProtocol,
)
from app.modules.analytics.repository import (
    ReportingRepositoryProtocol,
    SqlAlchemyReportingRepository,
)
from app.modules.auth.repository import AuthRepositoryProtocol, SqlAlchemyAuthRepository
from app.modules.bid_management.repository import BidRepositoryProtocol, SqlAlchemyBidRepository
from app.modules.boq.repository import BoqRepositoryProtocol, SqlAlchemyBoqRepository
from app.modules.categories.repository import (
    CategoryRepositoryProtocol,
    SqlAlchemyCategoryRepository,
)
from app.modules.documents.ocr import build_trocr_recognizer
from app.modules.documents.repository import (
    DocumentRepositoryProtocol,
    SqlAlchemyDocumentRepository,
)
from app.modules.organizations.repository import (
    OrganizationRepositoryProtocol,
    SqlAlchemyOrgRepository,
)
from app.modules.tenders.repository import SqlAlchemyTenderRepository, TenderRepositoryProtocol
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import (
    IngestionRepositoryProtocol,
    SqlAlchemyIngestionRepository,
)
from app.modules.websites.repository import SqlAlchemyWebsiteRepository, WebsiteRepositoryProtocol
from app.shared.database.base import set_organization_context
from app.shared.email.resend_client import (
    EmailServiceProtocol,
    NoOpEmailService,
    ResendEmailService,
)
from app.shared.storage.object_store import (
    LocalDiskObjectStorage,
    ObjectStorageProtocol,
    SupabaseObjectStorage,
)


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


def get_boq_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> BoqRepositoryProtocol:
    override = getattr(request.app.state, "boq_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyBoqRepository(session)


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


def get_document_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> DocumentRepositoryProtocol:
    override = getattr(request.app.state, "document_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyDocumentRepository(session)


def get_job_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> JobRepositoryProtocol:
    override = getattr(request.app.state, "job_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyJobRepository(session)


def get_bid_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> BidRepositoryProtocol:
    override = getattr(request.app.state, "bid_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyBidRepository(session)


def get_workflow_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> WorkflowRepositoryProtocol:
    override = getattr(request.app.state, "workflow_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        raise RuntimeError("Database session is not initialized.")
    return SqlAlchemyWorkflowRepository(session)


def get_optional_workflow_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),  # noqa: B008
) -> WorkflowRepositoryProtocol | None:
    override = getattr(request.app.state, "workflow_repo", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    if session is None:
        return None
    return SqlAlchemyWorkflowRepository(session)


def get_object_storage(request: Request) -> ObjectStorageProtocol:
    override = getattr(request.app.state, "object_storage", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    settings: Settings = get_app_settings(request)
    created: ObjectStorageProtocol
    if settings.supabase_url and settings.supabase_service_role_key:
        created = SupabaseObjectStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            bucket=settings.supabase_storage_bucket,
        )
    else:
        created = LocalDiskObjectStorage(
            root_dir=Path(settings.local_storage_dir),
            bucket=settings.supabase_storage_bucket,
        )
    request.app.state.object_storage = created
    return created


def get_embed_fn(request: Request) -> EmbedFn:
    override = getattr(request.app.state, "embed_fn", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    return resolve_passage_embedder(get_app_settings(request))


def get_query_embed_fn(request: Request) -> EmbedFn:
    override = getattr(request.app.state, "query_embed_fn", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    return resolve_query_embedder(get_app_settings(request))


def get_ocr_fn(request: Request) -> Callable[[bytes], str] | None:
    settings = get_app_settings(request)
    if not settings.enable_transformer_ocr:
        return None
    existing = getattr(request.app.state, "ocr_fn", None)
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    created = build_trocr_recognizer(settings.handwriting_ocr_model)
    request.app.state.ocr_fn = created
    return created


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


def get_email_service(request: Request) -> EmailServiceProtocol:
    override = getattr(request.app.state, "email_service", None)
    if override is not None:
        return override  # type: ignore[no-any-return]
    settings = get_app_settings(request)
    api_key = settings.effective_resend_api_key
    if api_key:
        created: EmailServiceProtocol = ResendEmailService(
            api_key=api_key,
            from_email=settings.resend_from_email,
        )
    else:
        created = NoOpEmailService()
    request.app.state.email_service = created
    return created
