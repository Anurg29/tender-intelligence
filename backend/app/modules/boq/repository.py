"""Repository protocol + SQLAlchemy & InMemory implementations for BOQ & Quotations."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.boq.calculator import calculate_quotation, q2, q4
from app.modules.boq.parser import ParsedBoqDocument
from app.modules.boq.schemas import (
    BoqDocumentOut,
    BoqItemOut,
    BoqItemRevisionCreate,
    BoqItemRevisionOut,
    QuotationAdjustmentInput,
    QuotationAdjustmentOut,
    QuotationApprovalCreate,
    QuotationApprovalOut,
    QuotationCreate,
    QuotationItemInput,
    QuotationItemOut,
    QuotationOut,
    QuotationUpdate,
    QuotationVersionOut,
)
from app.shared.database.models import (
    BoqDocument,
    BoqItem,
    BoqItemRevision,
    Quotation,
    QuotationAdjustment,
    QuotationApproval,
    QuotationItem,
    QuotationVersion,
)


class BoqRepositoryProtocol(Protocol):
    def create_boq_document(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        filename: str,
        sha256: str,
        storage_path: str,
        parsed: ParsedBoqDocument,
    ) -> tuple[BoqDocumentOut, list[BoqItemOut]]: ...

    def list_boq_documents(
        self, organization_id: UUID, tender_id: UUID
    ) -> list[BoqDocumentOut]: ...

    def list_boq_items(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        boq_document_id: UUID | None = None,
    ) -> list[BoqItemOut]: ...

    def add_item_revision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        boq_item_id: UUID,
        user_id: UUID | None,
        payload: BoqItemRevisionCreate,
    ) -> BoqItemOut | None: ...

    def create_quotation(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        payload: QuotationCreate,
    ) -> QuotationOut: ...

    def list_quotations(self, organization_id: UUID, tender_id: UUID) -> list[QuotationOut]: ...

    def get_quotation(self, organization_id: UUID, quotation_id: UUID) -> QuotationOut | None: ...

    def update_quotation(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationUpdate,
    ) -> QuotationOut | None: ...

    def record_approval(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationApprovalCreate,
    ) -> QuotationOut | None: ...


def _build_item_out(
    item: BoqItem | dict[str, Any], revisions: list[BoqItemRevisionOut]
) -> BoqItemOut:
    get = (lambda k: item[k]) if isinstance(item, dict) else (lambda k: getattr(item, k))
    latest = revisions[-1] if revisions else None
    return BoqItemOut(
        id=get("id"),
        boq_document_id=get("boq_document_id"),
        line_order=get("line_order"),
        section_name=get("section_name"),
        item_number=get("item_number"),
        description=get("description"),
        quantity=get("quantity"),
        unit=get("unit"),
        estimated_rate=get("estimated_rate"),
        estimated_amount=get("estimated_amount"),
        source_sheet=get("source_sheet"),
        source_row=get("source_row"),
        source_page=get("source_page"),
        extraction_confidence=float(get("extraction_confidence")),
        validation_flags=list(get("validation_flags") or []),
        effective_section_name=latest.section_name if latest else get("section_name"),
        effective_item_number=latest.item_number if latest else get("item_number"),
        effective_description=latest.description if latest else get("description"),
        effective_quantity=latest.quantity if latest else get("quantity"),
        effective_unit=latest.unit if latest else get("unit"),
        effective_estimated_rate=latest.estimated_rate if latest else get("estimated_rate"),
        effective_estimated_amount=latest.estimated_amount if latest else get("estimated_amount"),
        revision_count=len(revisions),
        latest_revision=latest,
    )


class SqlAlchemyBoqRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_boq_document(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        filename: str,
        sha256: str,
        storage_path: str,
        parsed: ParsedBoqDocument,
    ) -> tuple[BoqDocumentOut, list[BoqItemOut]]:
        doc = BoqDocument(
            organization_id=organization_id,
            tender_id=tender_id,
            uploaded_by_user_id=user_id,
            filename=filename,
            file_type=parsed.file_type,
            sha256=sha256,
            storage_path=storage_path,
            sheet_count=parsed.sheet_count,
            page_count=parsed.page_count,
            item_count=len(parsed.items),
            extraction_status=parsed.extraction_status,
            validation_summary=parsed.validation_summary,
            is_immutable=True,
        )
        self._session.add(doc)
        self._session.flush()

        item_outs: list[BoqItemOut] = []
        for p_item in parsed.items:
            row = BoqItem(
                organization_id=organization_id,
                tender_id=tender_id,
                boq_document_id=doc.id,
                line_order=p_item.line_order,
                section_name=p_item.section_name,
                item_number=p_item.item_number,
                description=p_item.description,
                quantity=p_item.quantity,
                unit=p_item.unit,
                estimated_rate=p_item.estimated_rate,
                estimated_amount=p_item.estimated_amount,
                source_sheet=p_item.source_sheet,
                source_row=p_item.source_row,
                source_page=p_item.source_page,
                extraction_confidence=p_item.extraction_confidence,
                validation_flags=p_item.validation_flags,
                raw_row=p_item.raw_row,
            )
            self._session.add(row)
            self._session.flush()
            item_outs.append(_build_item_out(row, []))

        doc_out = BoqDocumentOut(
            id=doc.id,
            organization_id=doc.organization_id,
            tender_id=doc.tender_id,
            filename=doc.filename,
            file_type=doc.file_type,  # type: ignore[arg-type]
            sha256=doc.sha256,
            sheet_count=doc.sheet_count,
            page_count=doc.page_count,
            item_count=doc.item_count,
            extraction_status=doc.extraction_status,  # type: ignore[arg-type]
            validation_summary=dict(doc.validation_summary or {}),
            is_immutable=doc.is_immutable,
            created_at=doc.created_at,
        )
        return doc_out, item_outs

    def list_boq_documents(self, organization_id: UUID, tender_id: UUID) -> list[BoqDocumentOut]:
        rows = self._session.scalars(
            select(BoqDocument)
            .where(
                BoqDocument.organization_id == organization_id,
                BoqDocument.tender_id == tender_id,
            )
            .order_by(BoqDocument.created_at.desc())
        ).all()
        return [
            BoqDocumentOut(
                id=d.id,
                organization_id=d.organization_id,
                tender_id=d.tender_id,
                filename=d.filename,
                file_type=d.file_type,  # type: ignore[arg-type]
                sha256=d.sha256,
                sheet_count=d.sheet_count,
                page_count=d.page_count,
                item_count=d.item_count,
                extraction_status=d.extraction_status,  # type: ignore[arg-type]
                validation_summary=dict(d.validation_summary or {}),
                is_immutable=d.is_immutable,
                created_at=d.created_at,
            )
            for d in rows
        ]

    def list_boq_items(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        boq_document_id: UUID | None = None,
    ) -> list[BoqItemOut]:
        stmt = select(BoqItem).where(
            BoqItem.organization_id == organization_id,
            BoqItem.tender_id == tender_id,
        )
        if boq_document_id is not None:
            stmt = stmt.where(BoqItem.boq_document_id == boq_document_id)
        items = self._session.scalars(stmt.order_by(BoqItem.line_order.asc())).all()
        if not items:
            return []
        item_ids = [i.id for i in items]
        revs = self._session.scalars(
            select(BoqItemRevision)
            .where(
                BoqItemRevision.organization_id == organization_id,
                BoqItemRevision.boq_item_id.in_(item_ids),
            )
            .order_by(BoqItemRevision.revision_number.asc())
        ).all()
        rev_map: dict[UUID, list[BoqItemRevisionOut]] = {}
        for r in revs:
            rev_map.setdefault(r.boq_item_id, []).append(
                BoqItemRevisionOut(
                    id=r.id,
                    boq_item_id=r.boq_item_id,
                    revision_number=r.revision_number,
                    section_name=r.section_name,
                    item_number=r.item_number,
                    description=r.description,
                    quantity=r.quantity,
                    unit=r.unit,
                    estimated_rate=r.estimated_rate,
                    estimated_amount=r.estimated_amount,
                    reason=r.reason,
                    created_at=r.created_at,
                )
            )
        return [_build_item_out(i, rev_map.get(i.id, [])) for i in items]

    def add_item_revision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        boq_item_id: UUID,
        user_id: UUID | None,
        payload: BoqItemRevisionCreate,
    ) -> BoqItemOut | None:
        item = self._session.scalars(
            select(BoqItem).where(
                BoqItem.organization_id == organization_id,
                BoqItem.tender_id == tender_id,
                BoqItem.id == boq_item_id,
            )
        ).first()
        if item is None:
            return None
        max_rev = self._session.scalar(
            select(func.max(BoqItemRevision.revision_number)).where(
                BoqItemRevision.boq_item_id == boq_item_id
            )
        )
        next_num = int(max_rev or 0) + 1
        est_amt = payload.estimated_amount
        if est_amt is None and payload.quantity is not None and payload.estimated_rate is not None:
            est_amt = q4(payload.quantity * payload.estimated_rate)
        rev = BoqItemRevision(
            organization_id=organization_id,
            tender_id=tender_id,
            boq_item_id=boq_item_id,
            revision_number=next_num,
            revised_by_user_id=user_id,
            section_name=payload.section_name,
            item_number=payload.item_number,
            description=payload.description,
            quantity=payload.quantity,
            unit=payload.unit,
            estimated_rate=payload.estimated_rate,
            estimated_amount=est_amt,
            reason=payload.reason,
        )
        self._session.add(rev)
        self._session.flush()
        all_items = self.list_boq_items(
            organization_id, tender_id, boq_document_id=item.boq_document_id
        )
        return next((i for i in all_items if i.id == boq_item_id), None)

    def _hydrate_quotation(self, q: Quotation) -> QuotationOut:
        boq_items = self.list_boq_items(
            q.organization_id, q.tender_id, boq_document_id=q.boq_document_id
        )
        boq_map = {i.id: i for i in boq_items}
        q_items = self._session.scalars(
            select(QuotationItem).where(
                QuotationItem.organization_id == q.organization_id,
                QuotationItem.quotation_id == q.id,
            )
        ).all()
        adjs = self._session.scalars(
            select(QuotationAdjustment)
            .where(
                QuotationAdjustment.organization_id == q.organization_id,
                QuotationAdjustment.quotation_id == q.id,
            )
            .order_by(QuotationAdjustment.sort_order.asc())
        ).all()
        vers = self._session.scalars(
            select(QuotationVersion)
            .where(
                QuotationVersion.organization_id == q.organization_id,
                QuotationVersion.quotation_id == q.id,
            )
            .order_by(QuotationVersion.version_number.desc())
        ).all()
        apps = self._session.scalars(
            select(QuotationApproval)
            .where(
                QuotationApproval.organization_id == q.organization_id,
                QuotationApproval.quotation_id == q.id,
            )
            .order_by(QuotationApproval.created_at.desc())
        ).all()

        item_outs: list[QuotationItemOut] = []
        for qi in q_items:
            bi = boq_map.get(qi.boq_item_id)
            direct = qi.material_cost + qi.labour_cost + qi.equipment_cost + qi.other_direct_cost
            buildup: Decimal | None = None
            if direct > 0:
                buildup = q4(
                    direct
                    * (Decimal("1") + qi.overhead_percent / Decimal("100"))
                    * (Decimal("1") + qi.profit_margin_percent / Decimal("100"))
                )
            item_outs.append(
                QuotationItemOut(
                    id=qi.id,
                    boq_item_id=qi.boq_item_id,
                    item_number=bi.effective_item_number if bi else None,
                    section_name=bi.effective_section_name if bi else None,
                    description=bi.effective_description if bi else "",
                    quantity=bi.effective_quantity if bi else None,
                    unit=bi.effective_unit if bi else None,
                    material_cost=qi.material_cost,
                    labour_cost=qi.labour_cost,
                    equipment_cost=qi.equipment_cost,
                    other_direct_cost=qi.other_direct_cost,
                    overhead_percent=qi.overhead_percent,
                    profit_margin_percent=qi.profit_margin_percent,
                    computed_rate_buildup=buildup,
                    quoted_rate=qi.quoted_rate,
                    tax_rate_percent=qi.tax_rate_percent,
                    item_amount=qi.item_amount,
                    tax_amount=qi.tax_amount,
                    remarks=qi.remarks,
                )
            )
        return QuotationOut(
            id=q.id,
            organization_id=q.organization_id,
            tender_id=q.tender_id,
            boq_document_id=q.boq_document_id,
            title=q.title,
            currency=q.currency,
            status=q.status,  # type: ignore[arg-type]
            current_version=q.current_version,
            is_tax_inclusive=q.is_tax_inclusive,
            separate_cover_required=q.separate_cover_required,
            rounding_mode=q.rounding_mode,  # type: ignore[arg-type]
            subtotal_amount=q.subtotal_amount,
            discount_total=q.discount_total,
            additional_charges_total=q.additional_charges_total,
            taxable_amount=q.taxable_amount,
            tax_total=q.tax_total,
            rounding_adjustment=q.rounding_adjustment,
            grand_total=q.grand_total,
            notes=q.notes,
            items=item_outs,
            adjustments=[
                QuotationAdjustmentOut(
                    id=a.id,
                    adjustment_type=a.adjustment_type,  # type: ignore[arg-type]
                    label=a.label,
                    calc_mode=a.calc_mode,  # type: ignore[arg-type]
                    value=a.value,
                    computed_amount=a.computed_amount,
                    sort_order=a.sort_order,
                )
                for a in adjs
            ],
            versions=[
                QuotationVersionOut(
                    id=v.id,
                    quotation_id=v.quotation_id,
                    version_number=v.version_number,
                    grand_total=v.grand_total,
                    note=v.note,
                    created_at=v.created_at,
                )
                for v in vers
            ],
            approvals=[
                QuotationApprovalOut(
                    id=ap.id,
                    quotation_id=ap.quotation_id,
                    version_number=ap.version_number,
                    decision=ap.decision,  # type: ignore[arg-type]
                    comments=ap.comments,
                    created_at=ap.created_at,
                )
                for ap in apps
            ],
            created_at=q.created_at,
            updated_at=q.updated_at,
        )

    def create_quotation(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        payload: QuotationCreate,
    ) -> QuotationOut:
        q = Quotation(
            organization_id=organization_id,
            tender_id=tender_id,
            boq_document_id=payload.boq_document_id,
            created_by_user_id=user_id,
            title=payload.title.strip(),
            currency=payload.currency.strip().upper() or "INR",
            is_tax_inclusive=payload.is_tax_inclusive,
            separate_cover_required=payload.separate_cover_required,
            rounding_mode=payload.rounding_mode,
            notes=payload.notes,
        )
        self._session.add(q)
        self._session.flush()

        boq_items = self.list_boq_items(
            organization_id, tender_id, boq_document_id=payload.boq_document_id
        )
        for bi in boq_items:
            self._session.add(
                QuotationItem(
                    organization_id=organization_id,
                    quotation_id=q.id,
                    boq_item_id=bi.id,
                )
            )
        self._session.flush()
        ver = QuotationVersion(
            organization_id=organization_id,
            quotation_id=q.id,
            version_number=1,
            created_by_user_id=user_id,
            snapshot={"title": q.title, "item_count": len(boq_items)},
            grand_total=Decimal("0.00"),
            note="Initial draft",
        )
        self._session.add(ver)
        self._session.flush()
        return self._hydrate_quotation(q)

    def list_quotations(self, organization_id: UUID, tender_id: UUID) -> list[QuotationOut]:
        rows = self._session.scalars(
            select(Quotation)
            .where(
                Quotation.organization_id == organization_id,
                Quotation.tender_id == tender_id,
            )
            .order_by(Quotation.updated_at.desc())
        ).all()
        return [self._hydrate_quotation(q) for q in rows]

    def get_quotation(self, organization_id: UUID, quotation_id: UUID) -> QuotationOut | None:
        q = self._session.scalars(
            select(Quotation).where(
                Quotation.organization_id == organization_id,
                Quotation.id == quotation_id,
            )
        ).first()
        return self._hydrate_quotation(q) if q else None

    def update_quotation(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationUpdate,
    ) -> QuotationOut | None:
        q = self._session.scalars(
            select(Quotation).where(
                Quotation.organization_id == organization_id,
                Quotation.id == quotation_id,
            )
        ).first()
        if q is None:
            return None

        if payload.title is not None:
            q.title = payload.title.strip()
        if payload.is_tax_inclusive is not None:
            q.is_tax_inclusive = payload.is_tax_inclusive
        if payload.separate_cover_required is not None:
            q.separate_cover_required = payload.separate_cover_required
        if payload.rounding_mode is not None:
            q.rounding_mode = payload.rounding_mode
        if payload.notes is not None:
            q.notes = payload.notes

        if payload.items is not None:
            existing_map = {
                qi.boq_item_id: qi
                for qi in self._session.scalars(
                    select(QuotationItem).where(
                        QuotationItem.organization_id == organization_id,
                        QuotationItem.quotation_id == q.id,
                    )
                ).all()
            }
            for inp in payload.items:
                row = existing_map.get(inp.boq_item_id)
                if row is None:
                    row = QuotationItem(
                        organization_id=organization_id,
                        quotation_id=q.id,
                        boq_item_id=inp.boq_item_id,
                    )
                    self._session.add(row)
                row.material_cost = inp.material_cost
                row.labour_cost = inp.labour_cost
                row.equipment_cost = inp.equipment_cost
                row.other_direct_cost = inp.other_direct_cost
                row.overhead_percent = inp.overhead_percent
                row.profit_margin_percent = inp.profit_margin_percent
                row.quoted_rate = inp.quoted_rate
                row.tax_rate_percent = inp.tax_rate_percent
                row.remarks = inp.remarks
            self._session.flush()

        boq_items = self.list_boq_items(
            organization_id, q.tender_id, boq_document_id=q.boq_document_id
        )
        qty_map = {i.id: i.effective_quantity for i in boq_items}
        q_items = self._session.scalars(
            select(QuotationItem).where(
                QuotationItem.organization_id == organization_id,
                QuotationItem.quotation_id == q.id,
            )
        ).all()

        if payload.adjustments is not None:
            self._session.execute(
                delete(QuotationAdjustment).where(
                    QuotationAdjustment.organization_id == organization_id,
                    QuotationAdjustment.quotation_id == q.id,
                )
            )
            adj_inputs = [
                (a.adjustment_type, a.label, a.calc_mode, a.value) for a in payload.adjustments
            ]
        else:
            existing_adjs = self._session.scalars(
                select(QuotationAdjustment)
                .where(
                    QuotationAdjustment.organization_id == organization_id,
                    QuotationAdjustment.quotation_id == q.id,
                )
                .order_by(QuotationAdjustment.sort_order.asc())
            ).all()
            adj_inputs = [
                (a.adjustment_type, a.label, a.calc_mode, a.value) for a in existing_adjs
            ]
            self._session.execute(
                delete(QuotationAdjustment).where(
                    QuotationAdjustment.organization_id == organization_id,
                    QuotationAdjustment.quotation_id == q.id,
                )
            )

        line_inputs: list[dict[str, Decimal | None]] = [
            {
                "quantity": qty_map.get(qi.boq_item_id),
                "material_cost": qi.material_cost,
                "labour_cost": qi.labour_cost,
                "equipment_cost": qi.equipment_cost,
                "other_direct_cost": qi.other_direct_cost,
                "overhead_percent": qi.overhead_percent,
                "profit_margin_percent": qi.profit_margin_percent,
                "quoted_rate": qi.quoted_rate,
                "tax_rate_percent": qi.tax_rate_percent,
            }
            for qi in q_items
        ]
        totals = calculate_quotation(
            line_inputs=line_inputs,
            adjustment_inputs=adj_inputs,
            is_tax_inclusive=q.is_tax_inclusive,
            rounding_mode=q.rounding_mode,
        )
        for qi, calc_line in zip(q_items, totals.lines, strict=True):
            qi.item_amount = calc_line.item_amount
            qi.tax_amount = calc_line.tax_amount
            if qi.quoted_rate is None and calc_line.effective_quoted_rate is not None:
                qi.quoted_rate = calc_line.effective_quoted_rate

        for idx, calc_adj in enumerate(totals.adjustments):
            self._session.add(
                QuotationAdjustment(
                    organization_id=organization_id,
                    quotation_id=q.id,
                    adjustment_type=calc_adj.adjustment_type,
                    label=calc_adj.label,
                    calc_mode=calc_adj.calc_mode,
                    value=calc_adj.value,
                    computed_amount=calc_adj.computed_amount,
                    sort_order=idx,
                )
            )

        q.subtotal_amount = totals.subtotal_amount
        q.discount_total = totals.discount_total
        q.additional_charges_total = totals.additional_charges_total
        q.taxable_amount = totals.taxable_amount
        q.tax_total = totals.tax_total
        q.rounding_adjustment = totals.rounding_adjustment
        q.grand_total = totals.grand_total
        if payload.create_version_snapshot:
            q.current_version += 1
            self._session.add(
                QuotationVersion(
                    organization_id=organization_id,
                    quotation_id=q.id,
                    version_number=q.current_version,
                    created_by_user_id=user_id,
                    snapshot={
                        "title": q.title,
                        "subtotal": str(q.subtotal_amount),
                        "grand_total": str(q.grand_total),
                    },
                    grand_total=q.grand_total,
                    note=payload.version_note or f"Snapshot v{q.current_version}",
                )
            )
        self._session.flush()
        return self._hydrate_quotation(q)

    def record_approval(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationApprovalCreate,
    ) -> QuotationOut | None:
        q = self._session.scalars(
            select(Quotation).where(
                Quotation.organization_id == organization_id,
                Quotation.id == quotation_id,
            )
        ).first()
        if q is None:
            return None
        self._session.add(
            QuotationApproval(
                organization_id=organization_id,
                quotation_id=q.id,
                version_number=q.current_version,
                decided_by_user_id=user_id,
                decision=payload.decision,
                comments=payload.comments,
            )
        )
        q.status = "in_review" if payload.decision == "submitted" else payload.decision
        self._session.flush()
        return self._hydrate_quotation(q)


class InMemoryBoqRepository:
    """Thread-safe test repository mirroring SqlAlchemyBoqRepository isolation."""

    def __init__(self) -> None:
        self.docs: dict[UUID, BoqDocumentOut] = {}
        self.items: dict[UUID, dict[str, Any]] = {}
        self.revisions: dict[UUID, list[BoqItemRevisionOut]] = {}
        self.quotations: dict[UUID, dict[str, Any]] = {}

    def create_boq_document(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        filename: str,
        sha256: str,
        storage_path: str,
        parsed: ParsedBoqDocument,
    ) -> tuple[BoqDocumentOut, list[BoqItemOut]]:
        _ = (user_id, storage_path)
        now = datetime.now(UTC)
        doc_id = uuid4()
        doc_out = BoqDocumentOut(
            id=doc_id,
            organization_id=organization_id,
            tender_id=tender_id,
            filename=filename,
            file_type=parsed.file_type,  # type: ignore[arg-type]
            sha256=sha256,
            sheet_count=parsed.sheet_count,
            page_count=parsed.page_count,
            item_count=len(parsed.items),
            extraction_status=parsed.extraction_status,  # type: ignore[arg-type]
            validation_summary=parsed.validation_summary,
            is_immutable=True,
            created_at=now,
        )
        self.docs[doc_id] = doc_out
        outs: list[BoqItemOut] = []
        for p in parsed.items:
            iid = uuid4()
            rec = {
                "id": iid,
                "organization_id": organization_id,
                "tender_id": tender_id,
                "boq_document_id": doc_id,
                "line_order": p.line_order,
                "section_name": p.section_name,
                "item_number": p.item_number,
                "description": p.description,
                "quantity": p.quantity,
                "unit": p.unit,
                "estimated_rate": p.estimated_rate,
                "estimated_amount": p.estimated_amount,
                "source_sheet": p.source_sheet,
                "source_row": p.source_row,
                "source_page": p.source_page,
                "extraction_confidence": p.extraction_confidence,
                "validation_flags": p.validation_flags,
            }
            self.items[iid] = rec
            self.revisions[iid] = []
            outs.append(_build_item_out(rec, []))
        return doc_out, outs

    def list_boq_documents(self, organization_id: UUID, tender_id: UUID) -> list[BoqDocumentOut]:
        return [
            d
            for d in self.docs.values()
            if d.organization_id == organization_id and d.tender_id == tender_id
        ]

    def list_boq_items(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        boq_document_id: UUID | None = None,
    ) -> list[BoqItemOut]:
        rows = [
            r
            for r in self.items.values()
            if r["organization_id"] == organization_id
            and r["tender_id"] == tender_id
            and (boq_document_id is None or r["boq_document_id"] == boq_document_id)
        ]
        rows.sort(key=lambda r: int(r["line_order"]))
        return [_build_item_out(r, self.revisions.get(r["id"], [])) for r in rows]

    def add_item_revision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        boq_item_id: UUID,
        user_id: UUID | None,
        payload: BoqItemRevisionCreate,
    ) -> BoqItemOut | None:
        _ = user_id
        rec = self.items.get(boq_item_id)
        if not rec or rec["organization_id"] != organization_id or rec["tender_id"] != tender_id:
            return None
        revs = self.revisions.setdefault(boq_item_id, [])
        est_amt = payload.estimated_amount
        if est_amt is None and payload.quantity is not None and payload.estimated_rate is not None:
            est_amt = q4(payload.quantity * payload.estimated_rate)
        revs.append(
            BoqItemRevisionOut(
                id=uuid4(),
                boq_item_id=boq_item_id,
                revision_number=len(revs) + 1,
                section_name=payload.section_name,
                item_number=payload.item_number,
                description=payload.description,
                quantity=payload.quantity,
                unit=payload.unit,
                estimated_rate=payload.estimated_rate,
                estimated_amount=est_amt,
                reason=payload.reason,
                created_at=datetime.now(UTC),
            )
        )
        return _build_item_out(rec, revs)

    def create_quotation(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        user_id: UUID | None,
        payload: QuotationCreate,
    ) -> QuotationOut:
        _ = user_id
        now = datetime.now(UTC)
        qid = uuid4()
        boq_items = self.list_boq_items(
            organization_id, tender_id, boq_document_id=payload.boq_document_id
        )
        items_dict: dict[UUID, QuotationItemInput] = {
            bi.id: QuotationItemInput(boq_item_id=bi.id) for bi in boq_items
        }
        state: dict[str, Any] = {
            "id": qid,
            "organization_id": organization_id,
            "tender_id": tender_id,
            "boq_document_id": payload.boq_document_id,
            "title": payload.title.strip(),
            "currency": payload.currency.strip().upper() or "INR",
            "status": "draft",
            "current_version": 1,
            "is_tax_inclusive": payload.is_tax_inclusive,
            "separate_cover_required": payload.separate_cover_required,
            "rounding_mode": payload.rounding_mode,
            "notes": payload.notes,
            "items": items_dict,
            "adjustments": [],
            "versions": [
                QuotationVersionOut(
                    id=uuid4(),
                    quotation_id=qid,
                    version_number=1,
                    grand_total=Decimal("0.00"),
                    note="Initial draft",
                    created_at=now,
                )
            ],
            "approvals": [],
            "created_at": now,
            "updated_at": now,
        }
        self.quotations[qid] = state
        return self._to_out(state)

    def _to_out(self, s: dict[str, Any]) -> QuotationOut:
        boq_items = self.list_boq_items(
            s["organization_id"], s["tender_id"], boq_document_id=s["boq_document_id"]
        )
        boq_map = {b.id: b for b in boq_items}
        item_inputs_list: list[QuotationItemInput] = list(s["items"].values())
        line_inputs: list[dict[str, Decimal | None]] = [
            {
                "quantity": boq_map[i.boq_item_id].effective_quantity
                if i.boq_item_id in boq_map
                else None,
                "material_cost": i.material_cost,
                "labour_cost": i.labour_cost,
                "equipment_cost": i.equipment_cost,
                "other_direct_cost": i.other_direct_cost,
                "overhead_percent": i.overhead_percent,
                "profit_margin_percent": i.profit_margin_percent,
                "quoted_rate": i.quoted_rate,
                "tax_rate_percent": i.tax_rate_percent,
            }
            for i in item_inputs_list
        ]
        adj_inps: list[QuotationAdjustmentInput] = s["adjustments"]
        totals = calculate_quotation(
            line_inputs=line_inputs,
            adjustment_inputs=[(a.adjustment_type, a.label, a.calc_mode, a.value) for a in adj_inps],
            is_tax_inclusive=s["is_tax_inclusive"],
            rounding_mode=s["rounding_mode"],
        )
        q_item_outs: list[QuotationItemOut] = []
        for i, calc in zip(item_inputs_list, totals.lines, strict=True):
            bi = boq_map.get(i.boq_item_id)
            q_item_outs.append(
                QuotationItemOut(
                    id=i.boq_item_id,
                    boq_item_id=i.boq_item_id,
                    item_number=bi.effective_item_number if bi else None,
                    section_name=bi.effective_section_name if bi else None,
                    description=bi.effective_description if bi else "",
                    quantity=bi.effective_quantity if bi else None,
                    unit=bi.effective_unit if bi else None,
                    material_cost=i.material_cost,
                    labour_cost=i.labour_cost,
                    equipment_cost=i.equipment_cost,
                    other_direct_cost=i.other_direct_cost,
                    overhead_percent=i.overhead_percent,
                    profit_margin_percent=i.profit_margin_percent,
                    computed_rate_buildup=calc.computed_rate_buildup,
                    quoted_rate=calc.effective_quoted_rate,
                    tax_rate_percent=i.tax_rate_percent,
                    item_amount=calc.item_amount,
                    tax_amount=calc.tax_amount,
                    remarks=i.remarks,
                )
            )
        return QuotationOut(
            id=s["id"],
            organization_id=s["organization_id"],
            tender_id=s["tender_id"],
            boq_document_id=s["boq_document_id"],
            title=s["title"],
            currency=s["currency"],
            status=s["status"],
            current_version=s["current_version"],
            is_tax_inclusive=s["is_tax_inclusive"],
            separate_cover_required=s["separate_cover_required"],
            rounding_mode=s["rounding_mode"],
            subtotal_amount=totals.subtotal_amount,
            discount_total=totals.discount_total,
            additional_charges_total=totals.additional_charges_total,
            taxable_amount=totals.taxable_amount,
            tax_total=totals.tax_total,
            rounding_adjustment=totals.rounding_adjustment,
            grand_total=totals.grand_total,
            notes=s["notes"],
            items=q_item_outs,
            adjustments=[
                QuotationAdjustmentOut(
                    id=uuid4(),
                    adjustment_type=a.adjustment_type,  # type: ignore[arg-type]
                    label=a.label,
                    calc_mode=a.calc_mode,  # type: ignore[arg-type]
                    value=a.value,
                    computed_amount=a.computed_amount,
                    sort_order=idx,
                )
                for idx, a in enumerate(totals.adjustments)
            ],
            versions=list(reversed(s["versions"])),
            approvals=list(reversed(s["approvals"])),
            created_at=s["created_at"],
            updated_at=s["updated_at"],
        )

    def list_quotations(self, organization_id: UUID, tender_id: UUID) -> list[QuotationOut]:
        return [
            self._to_out(s)
            for s in self.quotations.values()
            if s["organization_id"] == organization_id and s["tender_id"] == tender_id
        ]

    def get_quotation(self, organization_id: UUID, quotation_id: UUID) -> QuotationOut | None:
        s = self.quotations.get(quotation_id)
        if not s or s["organization_id"] != organization_id:
            return None
        return self._to_out(s)

    def update_quotation(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationUpdate,
    ) -> QuotationOut | None:
        _ = user_id
        s = self.quotations.get(quotation_id)
        if not s or s["organization_id"] != organization_id:
            return None
        if payload.title is not None:
            s["title"] = payload.title.strip()
        if payload.is_tax_inclusive is not None:
            s["is_tax_inclusive"] = payload.is_tax_inclusive
        if payload.separate_cover_required is not None:
            s["separate_cover_required"] = payload.separate_cover_required
        if payload.rounding_mode is not None:
            s["rounding_mode"] = payload.rounding_mode
        if payload.notes is not None:
            s["notes"] = payload.notes
        if payload.items is not None:
            for item in payload.items:
                s["items"][item.boq_item_id] = item
        if payload.adjustments is not None:
            s["adjustments"] = list(payload.adjustments)
        s["updated_at"] = datetime.now(UTC)
        out = self._to_out(s)
        if payload.create_version_snapshot:
            s["current_version"] += 1
            s["versions"].append(
                QuotationVersionOut(
                    id=uuid4(),
                    quotation_id=s["id"],
                    version_number=s["current_version"],
                    grand_total=q2(out.grand_total),
                    note=payload.version_note or f"Snapshot v{s['current_version']}",
                    created_at=datetime.now(UTC),
                )
            )
            out = self._to_out(s)
        return out

    def record_approval(
        self,
        *,
        organization_id: UUID,
        quotation_id: UUID,
        user_id: UUID | None,
        payload: QuotationApprovalCreate,
    ) -> QuotationOut | None:
        _ = user_id
        s = self.quotations.get(quotation_id)
        if not s or s["organization_id"] != organization_id:
            return None
        s["approvals"].append(
            QuotationApprovalOut(
                id=uuid4(),
                quotation_id=s["id"],
                version_number=s["current_version"],
                decision=payload.decision,
                comments=payload.comments,
                created_at=datetime.now(UTC),
            )
        )
        s["status"] = "in_review" if payload.decision == "submitted" else payload.decision
        return self._to_out(s)
