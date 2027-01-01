import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, trace_id_var
from app.infrastructure.ai.embeddings import EmbeddingError
from app.modules.websites.connectors.base import SafeHttpClient
from app.shared.cache import TieredCache
from app.shared.database.base import create_db_engine, create_session_factory

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory for the Tender Intelligence API."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        created_engine: Engine | None = None
        if getattr(app.state, "db_engine", None) is None:
            if resolved_settings.database_url:
                created_engine = create_db_engine(resolved_settings.sqlalchemy_database_url)
                app.state.db_engine = created_engine
                app.state.session_factory = create_session_factory(created_engine)
            else:
                app.state.db_engine = None
                app.state.session_factory = None

        created_http_client: SafeHttpClient | None = None
        if getattr(app.state, "http_client", None) is None:
            created_http_client = SafeHttpClient(
                timeout_seconds=resolved_settings.crawl_timeout_seconds,
                max_bytes=resolved_settings.crawl_max_response_bytes,
                user_agent=resolved_settings.crawl_user_agent,
            )
            app.state.http_client = created_http_client
        try:
            yield
        finally:
            if created_http_client is not None:
                created_http_client.close()
            if created_engine is not None:
                created_engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.cache = TieredCache(
        l2_max_entries=512,
        redis_rest_url=resolved_settings.upstash_redis_rest_url,
        redis_rest_token=resolved_settings.upstash_redis_rest_token,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_origin_regex=r"^https://frontend(-[a-z0-9-]+)?\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Retry-After", "X-Trace-Id", "ETag", "X-Cache-Tier"],
    )

    @app.middleware("http")
    async def attach_trace_id(request: Request, call_next: object) -> Response:
        trace_id = request.headers.get("X-Trace-Id") or str(uuid4())
        token = trace_id_var.set(trace_id)
        try:
            response: Response = await call_next(request)  # type: ignore[operator]
            response.headers["X-Trace-Id"] = trace_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if resolved_settings.app_env.lower() not in ("development", "test"):
                response.headers["Strict-Transport-Security"] = (
                    "max-age=63072000; includeSubDomains"
                )
            return response
        finally:
            trace_id_var.reset(token)

    @app.exception_handler(EmbeddingError)
    async def embedding_error_handler(_request: Request, exc: EmbeddingError) -> JSONResponse:
        logger.error("Embedding failed; nothing was indexed: %s", exc)
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Embedding service unavailable; the document was not indexed.",
                "trace_id": trace_id_var.get(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API exception: %s", exc)
        headers: dict[str, str] = {}
        origin = request.headers.get("origin")
        if origin and (
            origin in resolved_settings.cors_origins_list
            or (origin.startswith("https://frontend") and origin.endswith(".vercel.app"))
        ):
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"
            headers["Vary"] = "Origin"
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error.", "trace_id": trace_id_var.get()},
            headers=headers,
        )

    app.include_router(api_v1_router)
    return app


app = create_app()
