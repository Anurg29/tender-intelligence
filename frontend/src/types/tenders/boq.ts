export type BoqFileType = "xlsx" | "xls" | "pdf";
export type BoqExtractionStatus = "parsed" | "needs_review" | "failed";
export type QuotationStatus = "draft" | "in_review" | "approved" | "rejected" | "submitted";
export type RoundingMode = "none" | "nearest_1" | "nearest_10" | "nearest_100";
export type AdjustmentType = "discount" | "tax" | "charge";
export type CalcMode = "percent" | "fixed";
export type ApprovalDecision = "submitted" | "approved" | "rejected";

export interface BoqDocument {
  id: string;
  organization_id: string;
  tender_id: string;
  filename: string;
  file_type: BoqFileType;
  sha256: string;
  sheet_count: number;
  page_count: number;
  item_count: number;
  extraction_status: BoqExtractionStatus;
  validation_summary: Record<string, number>;
  is_immutable: boolean;
  created_at: string;
}

export interface BoqItemRevision {
  id: string;
  boq_item_id: string;
  revision_number: number;
  section_name?: string | null;
  item_number?: string | null;
  description: string;
  quantity?: string | number | null;
  unit?: string | null;
  estimated_rate?: string | number | null;
  estimated_amount?: string | number | null;
  reason?: string | null;
  created_at: string;
}

export interface BoqItem {
  id: string;
  boq_document_id: string;
  line_order: number;
  section_name?: string | null;
  item_number?: string | null;
  description: string;
  quantity?: string | number | null;
  unit?: string | null;
  estimated_rate?: string | number | null;
  estimated_amount?: string | number | null;
  source_sheet?: string | null;
  source_row?: number | null;
  source_page?: number | null;
  extraction_confidence: number;
  validation_flags: string[];
  effective_section_name?: string | null;
  effective_item_number?: string | null;
  effective_description: string;
  effective_quantity?: string | number | null;
  effective_unit?: string | null;
  effective_estimated_rate?: string | number | null;
  effective_estimated_amount?: string | number | null;
  revision_count: number;
  latest_revision?: BoqItemRevision | null;
}

export interface QuotationAdjustment {
  id?: string;
  adjustment_type: AdjustmentType;
  label: string;
  calc_mode: CalcMode;
  value: string | number;
  computed_amount?: string | number;
  sort_order?: number;
}

export interface QuotationItem {
  id: string;
  boq_item_id: string;
  item_number?: string | null;
  section_name?: string | null;
  description: string;
  quantity?: string | number | null;
  unit?: string | null;
  material_cost: string | number;
  labour_cost: string | number;
  equipment_cost: string | number;
  other_direct_cost: string | number;
  overhead_percent: string | number;
  profit_margin_percent: string | number;
  computed_rate_buildup?: string | number | null;
  quoted_rate?: string | number | null;
  tax_rate_percent?: string | number | null;
  item_amount: string | number;
  tax_amount: string | number;
  remarks?: string | null;
}

export interface QuotationVersion {
  id: string;
  quotation_id: string;
  version_number: number;
  grand_total: string | number;
  note?: string | null;
  created_at: string;
}

export interface QuotationApproval {
  id: string;
  quotation_id: string;
  version_number: number;
  decision: ApprovalDecision;
  comments?: string | null;
  created_at: string;
}

export interface Quotation {
  id: string;
  organization_id: string;
  tender_id: string;
  boq_document_id?: string | null;
  title: string;
  currency: string;
  status: QuotationStatus;
  current_version: number;
  is_tax_inclusive: boolean;
  separate_cover_required: boolean;
  rounding_mode: RoundingMode;
  subtotal_amount: string | number;
  discount_total: string | number;
  additional_charges_total: string | number;
  taxable_amount: string | number;
  tax_total: string | number;
  rounding_adjustment: string | number;
  grand_total: string | number;
  notes?: string | null;
  items: QuotationItem[];
  adjustments: QuotationAdjustment[];
  versions: QuotationVersion[];
  approvals: QuotationApproval[];
  created_at: string;
  updated_at: string;
}
