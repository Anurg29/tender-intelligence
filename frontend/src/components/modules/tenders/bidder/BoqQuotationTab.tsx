"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileUp,
  Plus,
  Save,
  Trash2,
} from "lucide-react";
import { Button, StatusItem } from "@/components/ui";
import { boqClient } from "@/lib/api/tenders/boq-client";
import { queryKeys } from "@/lib/api/tenders/query-keys";
import type {
  AdjustmentType,
  BoqDocument,
  BoqItem,
  CalcMode,
  Quotation,
  QuotationAdjustment,
  QuotationItem,
  RoundingMode,
} from "@/types/tenders/boq";

type SubScreen =
  | "upload"
  | "preview"
  | "table"
  | "rates"
  | "summary"
  | "financial"
  | "export";

const SUB_SCREENS: Array<[SubScreen, string]> = [
  ["upload", "1. Upload BOQ"],
  ["preview", "2. Extraction Preview"],
  ["table", "3. BOQ Table"],
  ["rates", "4. Rate Analysis"],
  ["summary", "5. Quotation Summary"],
  ["financial", "6. Financial Bid"],
  ["export", "7. Export & Approval"],
];

function num(v: string | number | null | undefined): number {
  const n = Number(v ?? 0);
  return Number.isFinite(n) ? n : 0;
}

export function BoqQuotationTab({
  tenderId,
  tenderRef,
}: {
  tenderId: string;
  tenderRef: string;
}) {
  const queryClient = useQueryClient();
  const [screen, setScreen] = useState<SubScreen>("upload");
  const [activeQuotation, setActiveQuotation] = useState<Quotation | null>(null);
  const [draftItems, setDraftItems] = useState<Record<string, QuotationItem>>({});
  const [adjustments, setAdjustments] = useState<QuotationAdjustment[]>([]);
  const [search, setSearch] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [editingItem, setEditingItem] = useState<BoqItem | null>(null);
  const [revDesc, setRevDesc] = useState("");
  const [revQty, setRevQty] = useState("");
  const [revUnit, setRevUnit] = useState("");
  const [revRate, setRevRate] = useState("");
  const [revReason, setRevReason] = useState("");
  const [newAdjLabel, setNewAdjLabel] = useState("");
  const [newAdjType, setNewAdjType] = useState<AdjustmentType>("tax");
  const [newAdjMode, setNewAdjMode] = useState<CalcMode>("percent");
  const [newAdjVal, setNewAdjVal] = useState("");
  const [roundingMode, setRoundingMode] = useState<RoundingMode>("none");
  const [taxInclusive, setTaxInclusive] = useState(false);
  const [separateCover, setSeparateCover] = useState(true);
  const [approvalComment, setApprovalComment] = useState("");

  const syncQuotationState = useCallback((q: Quotation | null) => {
    setActiveQuotation(q);
    if (!q) return;
    const map: Record<string, QuotationItem> = {};
    for (const qi of q.items) map[qi.boq_item_id] = qi;
    setDraftItems(map);
    setAdjustments(q.adjustments);
    setRoundingMode(q.rounding_mode);
    setTaxInclusive(q.is_tax_inclusive);
    setSeparateCover(q.separate_cover_required);
  }, []);

  const docsQuery = useQuery({
    queryKey: queryKeys.boq.documents(tenderId),
    queryFn: () => boqClient.listDocuments(tenderId),
  });
  const itemsQuery = useQuery({
    queryKey: queryKeys.boq.items(tenderId),
    queryFn: () => boqClient.listItems(tenderId),
  });
  const quotationsQuery = useQuery({
    queryKey: queryKeys.boq.quotations(tenderId),
    queryFn: () => boqClient.listQuotations(tenderId),
  });

  const docs = docsQuery.data ?? [];
  const items = itemsQuery.data ?? [];
  const quotations = quotationsQuery.data ?? [];

  const setDocs = useCallback(
    (updater: (prev: BoqDocument[]) => BoqDocument[]) => {
      queryClient.setQueryData<BoqDocument[]>(queryKeys.boq.documents(tenderId), (prev) =>
        updater(prev ?? []),
      );
    },
    [queryClient, tenderId],
  );
  const setItems = useCallback(
    (next: BoqItem[] | ((prev: BoqItem[]) => BoqItem[])) => {
      queryClient.setQueryData<BoqItem[]>(queryKeys.boq.items(tenderId), (prev) =>
        typeof next === "function" ? next(prev ?? []) : next,
      );
    },
    [queryClient, tenderId],
  );
  const setQuotations = useCallback(
    (updater: (prev: Quotation[]) => Quotation[]) => {
      queryClient.setQueryData<Quotation[]>(queryKeys.boq.quotations(tenderId), (prev) =>
        updater(prev ?? []),
      );
    },
    [queryClient, tenderId],
  );

  useEffect(() => {
    if (quotations.length > 0 && !activeQuotation) {
      syncQuotationState(quotations[0]);
    }
  }, [quotations, activeQuotation, syncQuotationState]);

  useEffect(() => {
    const qErr = docsQuery.error || itemsQuery.error || quotationsQuery.error;
    if (qErr) {
      setError(qErr instanceof Error ? qErr.message : "Could not load BOQ data.");
    }
  }, [docsQuery.error, itemsQuery.error, quotationsQuery.error]);

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((it) => {
      if (flaggedOnly && it.validation_flags.length === 0) return false;
      if (!q) return true;
      return (
        it.effective_description.toLowerCase().includes(q) ||
        (it.effective_item_number ?? "").toLowerCase().includes(q) ||
        (it.effective_section_name ?? "").toLowerCase().includes(q)
      );
    });
  }, [items, search, flaggedOnly]);

  async function handleUpload(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await boqClient.uploadBoq(tenderId, file);
      setDocs((prev) => [res.document, ...prev]);
      setItems(res.items);
      setNotice(
        `Extracted ${res.items.length} BOQ row(s) from ${res.document.filename}. Review flagged items before quoting.`,
      );
      setScreen("preview");
    } catch (e) {
      setError(e instanceof Error ? e.message : "BOQ upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveRevision() {
    if (!editingItem) return;
    setBusy(true);
    setError("");
    try {
      const updated = await boqClient.addItemRevision(tenderId, editingItem.id, {
        section_name: editingItem.effective_section_name,
        item_number: editingItem.effective_item_number,
        description: revDesc.trim() || editingItem.effective_description,
        quantity: revQty.trim() ? Number(revQty) : null,
        unit: revUnit.trim() || null,
        estimated_rate: revRate.trim() ? Number(revRate) : null,
        reason: revReason.trim() || "Manual extraction correction",
      });
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      setEditingItem(null);
      setNotice("Correction saved separately — original extracted BOQ row preserved.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save correction.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateQuotation() {
    setBusy(true);
    setError("");
    try {
      const q = await boqClient.createQuotation(tenderId, {
        boq_document_id: docs[0]?.id ?? null,
        title: `Financial Bid — ${tenderRef}`,
        currency: "INR",
        is_tax_inclusive: taxInclusive,
        separate_cover_required: separateCover,
        rounding_mode: roundingMode,
      });
      setQuotations((prev) => [q, ...prev]);
      syncQuotationState(q);
      setNotice("Draft quotation created. Enter your rates — no rates were invented.");
      setScreen("rates");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create quotation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveQuotation(snapshot = false) {
    if (!activeQuotation) return;
    setBusy(true);
    setError("");
    try {
      const updated = await boqClient.updateQuotation(activeQuotation.id, {
        is_tax_inclusive: taxInclusive,
        separate_cover_required: separateCover,
        rounding_mode: roundingMode,
        items: Object.values(draftItems).map((qi) => ({
          boq_item_id: qi.boq_item_id,
          material_cost: num(qi.material_cost),
          labour_cost: num(qi.labour_cost),
          equipment_cost: num(qi.equipment_cost),
          other_direct_cost: num(qi.other_direct_cost),
          overhead_percent: num(qi.overhead_percent),
          profit_margin_percent: num(qi.profit_margin_percent),
          quoted_rate: qi.quoted_rate !== null && qi.quoted_rate !== undefined && qi.quoted_rate !== "" ? num(qi.quoted_rate) : null,
          tax_rate_percent: qi.tax_rate_percent !== null && qi.tax_rate_percent !== undefined && qi.tax_rate_percent !== "" ? num(qi.tax_rate_percent) : null,
          remarks: qi.remarks ?? null,
        })),
        adjustments: adjustments.map((a) => ({
          adjustment_type: a.adjustment_type,
          label: a.label,
          calc_mode: a.calc_mode,
          value: num(a.value),
        })),
        create_version_snapshot: snapshot,
        version_note: snapshot ? `Saved snapshot v${activeQuotation.current_version + 1}` : undefined,
      });
      syncQuotationState(updated);
      setQuotations((prev) => prev.map((q) => (q.id === updated.id ? updated : q)));
      setNotice(snapshot ? `Saved new quotation version v${updated.current_version}.` : "Quotation recalculated and saved.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save quotation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleExport(format: "xlsx" | "pdf") {
    if (!activeQuotation) return;
    setBusy(true);
    setError("");
    try {
      const blob = await boqClient.exportQuotationBlob(activeQuotation.id, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `financial-bid-${tenderRef.replace(/\//g, "_")}-v${activeQuotation.current_version}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApproval(decision: "submitted" | "approved" | "rejected") {
    if (!activeQuotation) return;
    setBusy(true);
    setError("");
    try {
      const updated = await boqClient.recordApproval(
        activeQuotation.id,
        decision,
        approvalComment.trim() || undefined,
      );
      syncQuotationState(updated);
      setApprovalComment("");
      setNotice(`Quotation marked as ${decision.toUpperCase()}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approval update failed.");
    } finally {
      setBusy(false);
    }
  }

  function patchDraftItem(boqItemId: string, patch: Partial<QuotationItem>) {
    setDraftItems((prev) => ({
      ...prev,
      [boqItemId]: {
        ...(prev[boqItemId] ?? {
          id: boqItemId,
          boq_item_id: boqItemId,
          description: "",
          material_cost: 0,
          labour_cost: 0,
          equipment_cost: 0,
          other_direct_cost: 0,
          overhead_percent: 0,
          profit_margin_percent: 0,
          item_amount: 0,
          tax_amount: 0,
        }),
        ...patch,
      },
    }));
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Sub-navigation for the 7 BOQ & Quotation screens */}
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {SUB_SCREENS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setScreen(id)}
            style={{
              padding: "6px 12px",
              borderRadius: 8,
              border: screen === id ? "1px solid #2563eb" : "1px solid #e2e8f0",
              background: screen === id ? "#eff6ff" : "#ffffff",
              color: screen === id ? "#1d4ed8" : "#475569",
              fontSize: 12.5,
              fontWeight: 600,
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {busy && <StatusItem status="loading" label="Processing BOQ & Quotation..." />}
      {error && <StatusItem status="error" label={error} />}
      {notice && !error && <StatusItem status="success" label={notice} />}

      {/* 1. BOQ Document Upload */}
      {screen === "upload" && (
        <div className="card" style={{ borderColor: "#e2e8f0", textAlign: "center", padding: 32, display: "grid", gap: 12, justifyItems: "center" }}>
          <FileSpreadsheet size={34} color="#2563eb" />
          <h3 style={{ margin: 0, color: "#0f172a" }}>Upload BOQ Document (.xlsx, .xls, or .pdf)</h3>
          <p style={{ margin: 0, maxWidth: 520, fontSize: 13.5, color: "#64748b" }}>
            Original extracted BOQ values are saved immutably. Manual corrections are stored separately as revisions, and no market rates are ever invented.
          </p>
          <label className="btn btn-primary" style={{ cursor: "pointer" }}>
            <FileUp size={15} /> Choose BOQ File
            <input
              type="file"
              accept=".xlsx,.xls,.pdf"
              hidden
              onChange={(e) => {
                void handleUpload(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </label>
          {docs.length > 0 && (
            <div style={{ marginTop: 12, width: "100%", textAlign: "left", display: "grid", gap: 8 }}>
              <strong style={{ fontSize: 13 }}>Uploaded BOQ Files ({docs.length})</strong>
              {docs.map((d) => (
                <div key={d.id} style={{ padding: 10, borderRadius: 10, background: "#f8fafc", border: "1px solid #e2e8f0", display: "flex", justifyContent: "space-between", fontSize: 12.5 }}>
                  <span>
                    <strong>{d.filename}</strong> ({d.file_type.toUpperCase()} · {d.item_count} items)
                  </span>
                  <span className={`pill ${d.extraction_status === "parsed" ? "pill-emerald" : "pill-amber"}`}>
                    {d.extraction_status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 2. Extraction Preview */}
      {screen === "preview" && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <strong style={{ color: "#0f172a" }}>Extraction Validation Preview</strong>
            <Button variant="primary" size="sm" onClick={() => setScreen("table")}>
              Open Editable BOQ Table →
            </Button>
          </div>
          {docs[0] && (
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", fontSize: 12.5 }}>
              <span className="pill pill-blue">Items: {docs[0].item_count}</span>
              <span className="pill pill-amber">Flagged: {docs[0].validation_summary?.flagged_items ?? 0}</span>
              <span className="pill pill-slate">Missing Qty: {docs[0].validation_summary?.missing_quantities ?? 0}</span>
              <span className="pill pill-slate">Invalid Units: {docs[0].validation_summary?.invalid_units ?? 0}</span>
              <span className="pill pill-slate">Duplicates: {docs[0].validation_summary?.duplicate_items ?? 0}</span>
            </div>
          )}
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
                  <th style={{ textAlign: "left", padding: 8 }}>Source</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Item</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Description</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Qty</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Unit</th>
                  <th style={{ textAlign: "center", padding: 8 }}>Confidence</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Flags</th>
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: 8, whiteSpace: "nowrap" }}>
                      {it.source_sheet ? `${it.source_sheet}:R${it.source_row}` : `P${it.source_page}`}
                    </td>
                    <td style={{ padding: 8 }}>{it.item_number ?? "—"}</td>
                    <td style={{ padding: 8 }}>{it.description}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.quantity ?? "—"}</td>
                    <td style={{ padding: 8 }}>{it.unit ?? "—"}</td>
                    <td style={{ padding: 8, textAlign: "center" }}>
                      <span className={`pill ${it.extraction_confidence >= 0.8 ? "pill-emerald" : "pill-amber"}`}>
                        {Math.round(it.extraction_confidence * 100)}%
                      </span>
                    </td>
                    <td style={{ padding: 8 }}>
                      {it.validation_flags.length > 0 ? (
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "#b45309" }}>
                          <AlertTriangle size={13} /> {it.validation_flags.join(", ")}
                        </span>
                      ) : (
                        <CheckCircle2 size={14} color="#059669" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 3. Editable BOQ Table (Original preserved immutably) */}
      {screen === "table" && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 12 }}>
          <div style={{ display: "flex", gap: 10, justifyContent: "space-between", flexWrap: "wrap", alignItems: "center" }}>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search BOQ item, section, or description..."
              style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "7px 11px", fontSize: 13, minWidth: 240 }}
            />
            <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
              <label style={{ fontSize: 12.5, display: "inline-flex", gap: 6, alignItems: "center" }}>
                <input type="checkbox" checked={flaggedOnly} onChange={(e) => setFlaggedOnly(e.target.checked)} />
                Flagged only
              </label>
              <Button variant="primary" size="sm" leftIcon={<Calculator size={14} />} onClick={() => void handleCreateQuotation()}>
                {quotations.length > 0 ? "New Quotation Draft" : "Start Quotation"}
              </Button>
            </div>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
                  <th style={{ textAlign: "left", padding: 8 }}>Item #</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Description</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Qty</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Unit</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Est. Rate</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Est. Amount</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredItems.map((it) => (
                  <tr key={it.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: 8 }}>{it.effective_item_number ?? "—"}</td>
                    <td style={{ padding: 8 }}>
                      <div>{it.effective_description}</div>
                      {it.revision_count > 0 && (
                        <span className="pill pill-blue" style={{ marginTop: 4 }}>
                          Revised (v{it.revision_count}) · Original kept
                        </span>
                      )}
                    </td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.effective_quantity ?? "—"}</td>
                    <td style={{ padding: 8 }}>{it.effective_unit ?? "—"}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.effective_estimated_rate ?? "—"}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.effective_estimated_amount ?? "—"}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setEditingItem(it);
                          setRevDesc(it.effective_description);
                          setRevQty(it.effective_quantity != null ? String(it.effective_quantity) : "");
                          setRevUnit(it.effective_unit ?? "");
                          setRevRate(it.effective_estimated_rate != null ? String(it.effective_estimated_rate) : "");
                          setRevReason("");
                        }}
                      >
                        Correct
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {editingItem && (
            <div style={{ padding: 14, borderRadius: 12, background: "#eff6ff", border: "1px solid #bfdbfe", display: "grid", gap: 10 }}>
              <strong style={{ fontSize: 13 }}>Add Manual Correction (Original stays immutable)</strong>
              <input value={revDesc} onChange={(e) => setRevDesc(e.target.value)} placeholder="Description" style={{ padding: 8, borderRadius: 8, border: "1px solid #cbd5e1" }} />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 8 }}>
                <input type="number" min={0} value={revQty} onChange={(e) => setRevQty(e.target.value)} placeholder="Qty" style={{ padding: 8, borderRadius: 8, border: "1px solid #cbd5e1" }} />
                <input value={revUnit} onChange={(e) => setRevUnit(e.target.value)} placeholder="Unit" style={{ padding: 8, borderRadius: 8, border: "1px solid #cbd5e1" }} />
                <input type="number" min={0} value={revRate} onChange={(e) => setRevRate(e.target.value)} placeholder="Est. Rate" style={{ padding: 8, borderRadius: 8, border: "1px solid #cbd5e1" }} />
                <input value={revReason} onChange={(e) => setRevReason(e.target.value)} placeholder="Reason" style={{ padding: 8, borderRadius: 8, border: "1px solid #cbd5e1" }} />
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <Button variant="primary" size="sm" onClick={() => void handleSaveRevision()}>Save Revision</Button>
                <Button variant="secondary" size="sm" onClick={() => setEditingItem(null)}>Cancel</Button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 4. Rate Analysis */}
      {screen === "rates" && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 12 }}>
          {!activeQuotation ? (
            <div style={{ textAlign: "center", padding: 24 }}>
              <p style={{ color: "#64748b", fontSize: 13.5 }}>Create a draft quotation first to enter cost breakdown &amp; quoted rates.</p>
              <Button variant="primary" size="sm" onClick={() => void handleCreateQuotation()}>Create Draft Quotation</Button>
            </div>
          ) : (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                <strong>Rate Analysis — {activeQuotation.title} (v{activeQuotation.current_version})</strong>
                <div style={{ display: "flex", gap: 8 }}>
                  <Button variant="secondary" size="sm" leftIcon={<Save size={14} />} onClick={() => void handleSaveQuotation(false)}>
                    Recalculate &amp; Save
                  </Button>
                  <Button variant="primary" size="sm" onClick={() => void handleSaveQuotation(true)}>
                    Save Snapshot
                  </Button>
                </div>
              </div>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                  <thead>
                    <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
                      <th style={{ textAlign: "left", padding: 6 }}>Item</th>
                      <th style={{ textAlign: "right", padding: 6 }}>Qty</th>
                      <th style={{ padding: 6 }}>Material</th>
                      <th style={{ padding: 6 }}>Labour</th>
                      <th style={{ padding: 6 }}>Equip.</th>
                      <th style={{ padding: 6 }}>Other</th>
                      <th style={{ padding: 6 }}>Ovh %</th>
                      <th style={{ padding: 6 }}>Profit %</th>
                      <th style={{ padding: 6 }}>Quoted Rate</th>
                      <th style={{ textAlign: "right", padding: 6 }}>Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeQuotation.items.map((orig) => {
                      const qi = draftItems[orig.boq_item_id] ?? orig;
                      const cellStyle = { width: 72, padding: "4px 6px", border: "1px solid #cbd5e1", borderRadius: 6 };
                      return (
                        <tr key={orig.boq_item_id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                          <td style={{ padding: 6, maxWidth: 190 }}>{orig.description}</td>
                          <td style={{ padding: 6, textAlign: "right" }}>{orig.quantity ?? "—"}</td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={cellStyle} value={qi.material_cost} onChange={(e) => patchDraftItem(orig.boq_item_id, { material_cost: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={cellStyle} value={qi.labour_cost} onChange={(e) => patchDraftItem(orig.boq_item_id, { labour_cost: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={cellStyle} value={qi.equipment_cost} onChange={(e) => patchDraftItem(orig.boq_item_id, { equipment_cost: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={cellStyle} value={qi.other_direct_cost} onChange={(e) => patchDraftItem(orig.boq_item_id, { other_direct_cost: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={{ ...cellStyle, width: 58 }} value={qi.overhead_percent} onChange={(e) => patchDraftItem(orig.boq_item_id, { overhead_percent: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={{ ...cellStyle, width: 58 }} value={qi.profit_margin_percent} onChange={(e) => patchDraftItem(orig.boq_item_id, { profit_margin_percent: e.target.value })} /></td>
                          <td style={{ padding: 6 }}><input type="number" min={0} style={{ ...cellStyle, width: 84, fontWeight: 700 }} value={qi.quoted_rate ?? ""} placeholder="auto" onChange={(e) => patchDraftItem(orig.boq_item_id, { quoted_rate: e.target.value })} /></td>
                          <td style={{ padding: 6, textAlign: "right", fontWeight: 700 }}>{num(orig.item_amount).toFixed(2)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}

      {/* 5. Quotation Summary (Configurable GST, Discount, Charges, Rounding) */}
      {screen === "summary" && activeQuotation && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 14 }}>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center" }}>
            <label style={{ fontSize: 13, display: "inline-flex", gap: 6, alignItems: "center" }}>
              <input type="checkbox" checked={taxInclusive} onChange={(e) => setTaxInclusive(e.target.checked)} />
              Tax-Inclusive Rates
            </label>
            <label style={{ fontSize: 13, display: "inline-flex", gap: 6, alignItems: "center" }}>
              <input type="checkbox" checked={separateCover} onChange={(e) => setSeparateCover(e.target.checked)} />
              Separate-Cover Financial Bid
            </label>
            <label style={{ fontSize: 13, display: "inline-flex", gap: 6, alignItems: "center" }}>
              Rounding:
              <select value={roundingMode} onChange={(e) => setRoundingMode(e.target.value as RoundingMode)} style={{ border: "1px solid #cbd5e1", borderRadius: 6, padding: "4px 8px" }}>
                <option value="none">None (Exact .00)</option>
                <option value="nearest_1">Nearest 1</option>
                <option value="nearest_10">Nearest 10</option>
                <option value="nearest_100">Nearest 100</option>
              </select>
            </label>
          </div>

          <div style={{ display: "grid", gap: 8 }}>
            <strong style={{ fontSize: 13 }}>Configured Discounts, Taxes (GST) &amp; Charges</strong>
            {adjustments.map((adj, idx) => (
              <div key={`${adj.label}-${idx}`} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 12px", borderRadius: 8, background: "#f8fafc", border: "1px solid #e2e8f0", fontSize: 13 }}>
                <span>
                  <span className="pill pill-slate" style={{ marginRight: 8 }}>{adj.adjustment_type}</span>
                  <strong>{adj.label}</strong> ({adj.value} {adj.calc_mode === "percent" ? "%" : activeQuotation.currency})
                </span>
                <button type="button" onClick={() => setAdjustments((prev) => prev.filter((_, i) => i !== idx))} style={{ border: 0, background: "none", color: "#e11d48" }}>
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <select value={newAdjType} onChange={(e) => setNewAdjType(e.target.value as AdjustmentType)} style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "6px 8px", fontSize: 12.5 }}>
                <option value="tax">Tax / GST</option>
                <option value="discount">Discount</option>
                <option value="charge">Additional Charge</option>
              </select>
              <input value={newAdjLabel} onChange={(e) => setNewAdjLabel(e.target.value)} placeholder="e.g. CGST or Freight" style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "6px 10px", fontSize: 12.5 }} />
              <select value={newAdjMode} onChange={(e) => setNewAdjMode(e.target.value as CalcMode)} style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "6px 8px", fontSize: 12.5 }}>
                <option value="percent">Percent (%)</option>
                <option value="fixed">Fixed Amount</option>
              </select>
              <input type="number" min={0} value={newAdjVal} onChange={(e) => setNewAdjVal(e.target.value)} placeholder="Value" style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "6px 10px", width: 96, fontSize: 12.5 }} />
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Plus size={14} />}
                onClick={() => {
                  if (!newAdjLabel.trim() || !newAdjVal.trim()) return;
                  setAdjustments((prev) => [
                    ...prev,
                    { adjustment_type: newAdjType, label: newAdjLabel.trim(), calc_mode: newAdjMode, value: Number(newAdjVal) },
                  ]);
                  setNewAdjLabel("");
                  setNewAdjVal("");
                }}
              >
                Add
              </Button>
              <Button variant="primary" size="sm" onClick={() => void handleSaveQuotation(false)}>
                Apply &amp; Recalculate
              </Button>
            </div>
          </div>

          <div style={{ display: "grid", gap: 6, maxWidth: 360, marginLeft: "auto", width: "100%", fontSize: 13.5 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Subtotal</span><strong>{num(activeQuotation.subtotal_amount).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Discounts</span><strong>-{num(activeQuotation.discount_total).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Additional Charges</span><strong>{num(activeQuotation.additional_charges_total).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Taxable Amount</span><strong>{num(activeQuotation.taxable_amount).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Taxes (Configured)</span><strong>{num(activeQuotation.tax_total).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Rounding</span><strong>{num(activeQuotation.rounding_adjustment).toFixed(2)}</strong></div>
            <div style={{ display: "flex", justifyContent: "space-between", borderTop: "2px solid #0f172a", paddingTop: 8, fontSize: 16 }}>
              <strong>Grand Total ({activeQuotation.currency})</strong>
              <strong>{num(activeQuotation.grand_total).toFixed(2)}</strong>
            </div>
          </div>
        </div>
      )}

      {/* 6. Financial Bid Preview */}
      {screen === "financial" && activeQuotation && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 12 }}>
          {activeQuotation.separate_cover_required && (
            <div className="notice-banner notice-info">
              <strong>Separate-Cover Financial Bid:</strong> Keep this schedule separate from the Technical / Compliance Bid dossier.
            </div>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <strong>{activeQuotation.title} — v{activeQuotation.current_version}</strong>
            <span className="pill pill-blue">{activeQuotation.status.toUpperCase()}</span>
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
                  <th style={{ textAlign: "left", padding: 8 }}>Item</th>
                  <th style={{ textAlign: "left", padding: 8 }}>Description</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Qty</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Quoted Rate</th>
                  <th style={{ textAlign: "right", padding: 8 }}>Amount</th>
                </tr>
              </thead>
              <tbody>
                {activeQuotation.items.map((it) => (
                  <tr key={it.boq_item_id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: 8 }}>{it.item_number ?? "—"}</td>
                    <td style={{ padding: 8 }}>{it.description}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.quantity ?? "—"}</td>
                    <td style={{ padding: 8, textAlign: "right" }}>{it.quoted_rate != null ? num(it.quoted_rate).toFixed(2) : "—"}</td>
                    <td style={{ padding: 8, textAlign: "right", fontWeight: 700 }}>{num(it.item_amount).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ textAlign: "right", fontSize: 16, fontWeight: 700 }}>
            Grand Total: {activeQuotation.currency} {num(activeQuotation.grand_total).toFixed(2)}
          </div>
        </div>
      )}

      {/* 7. Export & Approval */}
      {screen === "export" && activeQuotation && (
        <div className="card" style={{ borderColor: "#e2e8f0", display: "grid", gap: 16 }}>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Button variant="primary" size="sm" leftIcon={<Download size={14} />} onClick={() => void handleExport("xlsx")}>
              Export BOQ Excel (.xlsx)
            </Button>
            <Button variant="accent" size="sm" leftIcon={<Download size={14} />} onClick={() => void handleExport("pdf")}>
              Export Financial Bid (.pdf)
            </Button>
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            <strong style={{ fontSize: 13 }}>Approval Workflow (v{activeQuotation.current_version})</strong>
            <input
              value={approvalComment}
              onChange={(e) => setApprovalComment(e.target.value)}
              placeholder="Optional approval or review note..."
              style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "8px 10px", fontSize: 13 }}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <Button variant="secondary" size="sm" onClick={() => void handleApproval("submitted")}>Submit for Review</Button>
              <Button variant="primary" size="sm" onClick={() => void handleApproval("approved")}>Approve</Button>
              <Button variant="danger" size="sm" onClick={() => void handleApproval("rejected")}>Reject</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
