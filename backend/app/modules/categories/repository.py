from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import CategoryMasterRecord
from app.shared.database.models import CategoryMaster


class CategoryRepositoryProtocol(Protocol):
    def list_categories(self, *, active_only: bool = True) -> list[CategoryMasterRecord]: ...

    def get_keyword_map(self) -> dict[str, tuple[str, ...]]: ...

    def upsert_category(
        self,
        *,
        slug: str,
        display_name: str,
        description: str | None = None,
        keywords: list[str] | None = None,
        is_active: bool = True,
        sort_order: int = 100,
    ) -> tuple[CategoryMasterRecord, bool]: ...


def _orm_to_record(row: CategoryMaster) -> CategoryMasterRecord:
    return CategoryMasterRecord(
        id=row.id,
        slug=row.slug,
        display_name=row.display_name,
        description=row.description,
        keywords=list(row.keywords or []),
        is_active=bool(row.is_active),
        sort_order=int(row.sort_order),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def normalize_keywords(keywords: list[str] | None) -> list[str]:
    """Normalize and deduplicate category keywords while preserving order."""
    if not keywords:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in keywords:
        val = raw.lower().strip()
        if val and val not in seen:
            seen.add(val)
            cleaned.append(val)
    return cleaned


class SqlAlchemyCategoryRepository:
    """SQLAlchemy 2.0 repository for DB-backed tender category_master records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_categories(self, *, active_only: bool = True) -> list[CategoryMasterRecord]:
        stmt = select(CategoryMaster)
        if active_only:
            stmt = stmt.where(CategoryMaster.is_active.is_(True))
        stmt = stmt.order_by(CategoryMaster.sort_order.asc(), CategoryMaster.slug.asc())
        return [_orm_to_record(row) for row in self._session.scalars(stmt).all()]

    def get_keyword_map(self) -> dict[str, tuple[str, ...]]:
        rows = self.list_categories(active_only=True)
        return {row.slug: tuple(row.keywords) for row in rows if row.keywords}

    def upsert_category(
        self,
        *,
        slug: str,
        display_name: str,
        description: str | None = None,
        keywords: list[str] | None = None,
        is_active: bool = True,
        sort_order: int = 100,
    ) -> tuple[CategoryMasterRecord, bool]:
        normalized_slug = slug.strip().lower()
        cleaned_keywords = normalize_keywords(keywords)
        existing = self._session.scalars(
            select(CategoryMaster).where(CategoryMaster.slug == normalized_slug)
        ).first()
        now = datetime.now(UTC)

        if existing is not None:
            existing.display_name = display_name.strip()
            existing.description = description.strip() if description else None
            existing.keywords = cleaned_keywords
            existing.is_active = is_active
            existing.sort_order = sort_order
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_record(existing), False

        created = CategoryMaster(
            id=uuid4(),
            slug=normalized_slug,
            display_name=display_name.strip(),
            description=description.strip() if description else None,
            keywords=cleaned_keywords,
            is_active=is_active,
            sort_order=sort_order,
            created_at=now,
            updated_at=now,
        )
        self._session.add(created)
        self._session.flush()
        self._session.refresh(created)
        return _orm_to_record(created), True
