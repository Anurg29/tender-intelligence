from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

BoqFileType = Literal["xlsx", "xls", "pdf"]
BoqExtractionStatus = Literal["parsed", "needs_review", "failed"]
QuotationStatus = Literal["draft", "in_review", "approved", "rejected", "submitted"]
RoundingMode = Literal["none", "nearest_1", "nearest_10", "nearest_100"]
AdjustmentType = Literal["discount", "tax", "charge"]
CalcMode = Literal["percent", "fixed"]
ApprovalDecision = Literal["submitted", "approved", "rejected"]


class BoqDocumentOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID
    filename: str
    file_type: BoqFileType
    sha256: str
    sheet_count: int
    page_count: int
    item_count: int
    extraction_status: BoqExtractionStatus
    validation_summary: dict[str, Any] = Field(default_factory=dict)
    is_immutable: bool = True
    created_at: datetime


class BoqItemRevisionOut(BaseModel):
    id: UUID
    boq_item_id: UUID
    revision_number: int
    section_name: str | None = None
    item_number: str | None = None
    description: str
    quantity: Decimal | None = None
    unit: str | None = None
    estimated_rate: Decimal | None = None
    estimated_amount: Decimal | None = None
    reason: str | None = None
    created_at: datetime


class BoqItemOut(BaseModel):
    id: UUID
    boq_document_id: UUID
    line_order: int
    # Immutable original extracted values
    section_name: str | None = None
    item_number: str | None = None
    description: str
    quantity: Decimal | None = None
    unit: str | None = None
    estimated_rate: Decimal | None = None
    estimated_amount: Decimal | None = None
    source_sheet: str | None = None
    source_row: int | None = None
    source_page: int | None = None
    extraction_confidence: float
    validation_flags: list[str] = Field(default_factory=list)
    # Effective values (latest revision overrides originals without mutating them)
    effective_section_name: str | None = None
    effective_item_number: str | None = None
    effective_description: str
    effective_quantity: Decimal | None = None
    effective_unit: str | None = None
    effective_estimated_rate: Decimal | None = None
    effective_estimated_amount: Decimal | None = None
    revision_count: int = 0
    latest_revision: BoqItemRevisionOut | None = None


class BoqUploadOut(BaseModel):
    document: BoqDocumentOut
    items: list[BoqItemOut]


class BoqItemRevisionCreate(BaseModel):
    section_name: str | None = Field(default=None, max_length=300)
    item_number: str | None = Field(default=None, max_length=60)
    description: str = Field(min_length=1, max_length=4000)
    quantity: Decimal | None = None
    unit: str | None = Field(default=None, max_length=40)
    estimated_rate: Decimal | None = None
    estimated_amount: Decimal | None = None
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("quantity", "estimated_rate", "estimated_amount")
    @classmethod
    def reject_negative(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("Value cannot be negative.")
        return value


class QuotationItemInput(BaseModel):
    boq_item_id: UUID
    material_cost: Decimal = Decimal("0")
    labour_cost: Decimal = Decimal("0")
    equipment_cost: Decimal = Decimal("0")
    other_direct_cost: Decimal = Decimal("0")
    overhead_percent: Decimal = Decimal("0")
    profit_margin_percent: Decimal = Decimal("0")
    quoted_rate: Decimal | None = None
    tax_rate_percent: Decimal | None = None
    remarks: str | None = Field(default=None, max_length=500)

    @field_validator(
        "material_cost",
        "labour_cost",
        "equipment_cost",
        "other_direct_cost",
        "overhead_percent",
        "profit_margin_percent",
        "quoted_rate",
        "tax_rate_percent",
    )
    @classmethod
    def reject_negative_rate(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("Costs, rates, margins, and tax percentages cannot be negative.")
        return value


class QuotationAdjustmentInput(BaseModel):
    adjustment_type: AdjustmentType
    label: str = Field(min_length=1, max_length=160)
    calc_mode: CalcMode
    value: Decimal

    @field_validator("value")
    @classmethod
    def reject_negative_adjustment(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError("Adjustment value cannot be negative.")
        return value


class QuotationAdjustmentOut(BaseModel):
    id: UUID
    adjustment_type: AdjustmentType
    label: str
    calc_mode: CalcMode
    value: Decimal
    computed_amount: Decimal
    sort_order: int = 0


class QuotationItemOut(BaseModel):
    id: UUID
    boq_item_id: UUID
    item_number: str | None = None
    section_name: str | None = None
    description: str
    quantity: Decimal | None = None
    unit: str | None = None
    material_cost: Decimal
    labour_cost: Decimal
    equipment_cost: Decimal
    other_direct_cost: Decimal
    overhead_percent: Decimal
    profit_margin_percent: Decimal
    computed_rate_buildup: Decimal | None = None
    quoted_rate: Decimal | None = None
    tax_rate_percent: Decimal | None = None
    item_amount: Decimal
    tax_amount: Decimal
    remarks: str | None = None


class QuotationCreate(BaseModel):
    boq_document_id: UUID | None = None
    title: str = Field(min_length=2, max_length=240)
    currency: str = Field(default="INR", max_length=8)
    is_tax_inclusive: bool = False
    separate_cover_required: bool = True
    rounding_mode: RoundingMode = "none"
    notes: str | None = Field(default=None, max_length=2000)


class QuotationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    is_tax_inclusive: bool | None = None
    separate_cover_required: bool | None = None
    rounding_mode: RoundingMode | None = None
    notes: str | None = Field(default=None, max_length=2000)
    items: list[QuotationItemInput] | None = None
    adjustments: list[QuotationAdjustmentInput] | None = None
    create_version_snapshot: bool = False
    version_note: str | None = Field(default=None, max_length=400)


class QuotationApprovalCreate(BaseModel):
    decision: ApprovalDecision
    comments: str | None = Field(default=None, max_length=1000)


class QuotationApprovalOut(BaseModel):
    id: UUID
    quotation_id: UUID
    version_number: int
    decision: ApprovalDecision
    comments: str | None = None
    created_at: datetime


class QuotationVersionOut(BaseModel):
    id: UUID
    quotation_id: UUID
    version_number: int
    grand_total: Decimal
    note: str | None = None
    created_at: datetime


class QuotationOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID
    boq_document_id: UUID | None = None
    title: str
    currency: str
    status: QuotationStatus
    current_version: int
    is_tax_inclusive: bool
    separate_cover_required: bool
    rounding_mode: RoundingMode
    subtotal_amount: Decimal
    discount_total: Decimal
    additional_charges_total: Decimal
    taxable_amount: Decimal
    tax_total: Decimal
    rounding_adjustment: Decimal
    grand_total: Decimal
    notes: str | None = None
    items: list[QuotationItemOut] = Field(default_factory=list)
    adjustments: list[QuotationAdjustmentOut] = Field(default_factory=list)
    versions: list[QuotationVersionOut] = Field(default_factory=list)
    approvals: list[QuotationApprovalOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
