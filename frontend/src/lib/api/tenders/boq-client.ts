import { rawFetch, request } from "@/lib/api/tenders/api-client";
import type {
  ApprovalDecision,
  BoqDocument,
  BoqItem,
  Quotation,
  QuotationAdjustment,
  RoundingMode,
} from "@/types/tenders/boq";

export const boqClient = {
  async uploadBoq(tenderId: string, file: File): Promise<{ document: BoqDocument; items: BoqItem[] }> {
    const fd = new FormData();
    fd.append("file", file);
    return request(`/boq/tenders/${tenderId}/upload`, {
      method: "POST",
      body: fd,
    });
  },

  async listDocuments(tenderId: string): Promise<BoqDocument[]> {
    return request(`/boq/tenders/${tenderId}/documents`);
  },

  async listItems(tenderId: string, boqDocumentId?: string): Promise<BoqItem[]> {
    const qs = boqDocumentId ? `?boq_document_id=${encodeURIComponent(boqDocumentId)}` : "";
    return request(`/boq/tenders/${tenderId}/items${qs}`);
  },

  async addItemRevision(
    tenderId: string,
    boqItemId: string,
    payload: {
      section_name?: string | null;
      item_number?: string | null;
      description: string;
      quantity?: number | null;
      unit?: string | null;
      estimated_rate?: number | null;
      reason?: string | null;
    },
  ): Promise<BoqItem> {
    return request(`/boq/tenders/${tenderId}/items/${boqItemId}/revisions`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async listQuotations(tenderId: string): Promise<Quotation[]> {
    return request(`/boq/tenders/${tenderId}/quotations`);
  },

  async createQuotation(
    tenderId: string,
    payload: {
      boq_document_id?: string | null;
      title: string;
      currency?: string;
      is_tax_inclusive?: boolean;
      separate_cover_required?: boolean;
      rounding_mode?: RoundingMode;
    },
  ): Promise<Quotation> {
    return request(`/boq/tenders/${tenderId}/quotations`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async updateQuotation(
    quotationId: string,
    payload: {
      is_tax_inclusive?: boolean;
      separate_cover_required?: boolean;
      rounding_mode?: RoundingMode;
      items?: Array<{
        boq_item_id: string;
        material_cost: number;
        labour_cost: number;
        equipment_cost: number;
        other_direct_cost: number;
        overhead_percent: number;
        profit_margin_percent: number;
        quoted_rate: number | null;
        tax_rate_percent: number | null;
        remarks?: string | null;
      }>;
      adjustments?: QuotationAdjustment[];
      create_version_snapshot?: boolean;
      version_note?: string;
    },
  ): Promise<Quotation> {
    return request(`/boq/quotations/${quotationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  async recordApproval(
    quotationId: string,
    decision: ApprovalDecision,
    comments?: string,
  ): Promise<Quotation> {
    return request(`/boq/quotations/${quotationId}/approvals`, {
      method: "POST",
      body: JSON.stringify({ decision, comments }),
    });
  },

  async exportQuotationBlob(quotationId: string, format: "xlsx" | "pdf"): Promise<Blob> {
    const res = await rawFetch(`/boq/quotations/${quotationId}/export?format=${format}`);
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    return res.blob();
  },
};
