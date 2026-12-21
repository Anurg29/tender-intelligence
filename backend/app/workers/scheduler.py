import argparse
import logging
import signal
import time

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.infrastructure.ai.embeddings import resolve_passage_embedder
from app.modules.tenders.repository import SqlAlchemyTenderRepository
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import SqlAlchemyIngestionRepository
from app.modules.websites.repository import SqlAlchemyWebsiteRepository
from app.modules.websites.sync_service import sync_single_website
from app.shared.database.base import (
    create_db_engine,
    create_session_factory,
    set_organization_context,
)

logger = logging.getLogger(__name__)

_DEFAULT_POLL_SECONDS = 4 * 60 * 60  # 4 hours
_STOP_REQUESTED = False


def _handle_stop(signum: int, _frame: object) -> None:
    global _STOP_REQUESTED
    logger.info("Received signal %s; stopping scheduler after current cycle.", signum)
    _STOP_REQUESTED = True


def run_sync_cycle(settings: Settings) -> int:
    """Fetch all due website_links from DB and update changed info indexes."""
    engine = create_db_engine(settings.sqlalchemy_database_url)
    SessionLocal = create_session_factory(engine)
    http_client = SafeHttpClient(
        timeout_seconds=settings.crawl_timeout_seconds,
        max_bytes=settings.crawl_max_response_bytes,
        user_agent=settings.crawl_user_agent,
    )
    processed = 0
    try:
        with SessionLocal() as session:
            with session.begin():
                due_links = SqlAlchemyWebsiteRepository(session).list_due_website_links(limit=100)

        for link in due_links:
            with SessionLocal() as session:
                with session.begin():
                    set_organization_context(session, link.organization_id)
                    res = sync_single_website(
                        organization_id=link.organization_id,
                        website_id=link.id,
                        user_id=link.created_by_user_id,
                        website_repo=SqlAlchemyWebsiteRepository(session),
                        tender_repo=SqlAlchemyTenderRepository(session),
                        ingestion_repo=SqlAlchemyIngestionRepository(session),
                        http_client=http_client,
                        embed_fn=resolve_passage_embedder(settings),
                        embedding_model_name=settings.embedding_model,
                    )
                    processed += 1
                    logger.info(
                        "Synced website link",
                        extra={
                            "extra_fields": {
                                "website_id": str(res.website_id),
                                "status": res.status,
                                "changed": res.content_changed,
                                "chunks": res.chunks_indexed,
                            }
                        },
                    )
    finally:
        http_client.close()
        engine.dispose()
    return processed


def main() -> None:
    parser = argparse.ArgumentParser(description="4-hour DB URL fetch & re-index worker")
    parser.add_argument("--once", action="store_true", help="Run one sync cycle and exit")
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=_DEFAULT_POLL_SECONDS,
        help="Polling interval in seconds (default: 14400 = 4 hours)",
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)

    if args.once:
        count = run_sync_cycle(settings)
        logger.info("Single sync cycle completed. Processed %d links.", count)
        return

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)
    logger.info("Starting 4-hour DB website sync worker (interval=%ss).", args.interval_seconds)
    while not _STOP_REQUESTED:
        run_sync_cycle(settings)
        for _ in range(args.interval_seconds):
            if _STOP_REQUESTED:
                break
            time.sleep(1)


if __name__ == "__main__":
    main()
