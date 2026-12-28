import { sessionStore } from "@/lib/api/tenders/api-client";
import type {
  ApprovalDecision,
  BoqDocument,
  BoqItem,
  Quotation,
  QuotationAdjustment,
  RoundingMode,
} from "@/types/tenders/boq";

const API_BASE =
  (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1").replace(/\/+$/, "");

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const sess = sessionStore.get();
  return {
    ...(sess?.access_token ? { Authorization: `Bearer ${sess.access_token}` } : {}),
    ...(extra ?? {}),
  };
}

async function parseResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data.detail) msg = data.detail;
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export const boqClient = {
  async uploadBoq(tenderId: string, file: File): Promise<{ document: BoqDocument; items: BoqItem[] }> {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/upload`, {
      method: "POST",
      headers: authHeaders(),
      body: fd,
    });
    return parseResponse(res);
  },

  async listDocuments(tenderId: string): Promise<BoqDocument[]> {
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/documents`, {
      headers: authHeaders(),
    });
    return parseResponse(res);
  },

  async listItems(tenderId: string, boqDocumentId?: string): Promise<BoqItem[]> {
    const qs = boqDocumentId ? `?boq_document_id=${encodeURIComponent(boqDocumentId)}` : "";
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/items${qs}`, {
      headers: authHeaders(),
    });
    return parseResponse(res);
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
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/items/${boqItemId}/revisions`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });
    return parseResponse(res);
  },

  async listQuotations(tenderId: string): Promise<Quotation[]> {
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/quotations`, {
      headers: authHeaders(),
    });
    return parseResponse(res);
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
    const res = await fetch(`${API_BASE}/boq/tenders/${tenderId}/quotations`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });
    return parseResponse(res);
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
    const res = await fetch(`${API_BASE}/boq/quotations/${quotationId}`, {
      method: "PATCH",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });
    return parseResponse(res);
  },

  async recordApproval(
    quotationId: string,
    decision: ApprovalDecision,
    comments?: string,
  ): Promise<Quotation> {
    const res = await fetch(`${API_BASE}/boq/quotations/${quotationId}/approvals`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ decision, comments }),
    });
    return parseResponse(res);
  },

  async exportQuotationBlob(quotationId: string, format: "xlsx" | "pdf"): Promise<Blob> {
    const res = await fetch(`${API_BASE}/boq/quotations/${quotationId}/export?format=${format}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    return res.blob();
  },
};
