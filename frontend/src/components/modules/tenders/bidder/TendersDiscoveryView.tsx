"use client";

import { FormEvent, useState } from "react";
import {
  ArrowRight,
  FileSearch,
  FileUp,
  MapPin,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import {
  AiButton,
  Button,
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { apiClient, type TenderQueryParams } from "@/lib/api/tenders/api-client";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "@/lib/services/tenders/formatters";
import type { CategoryMaster, Tender, TenderSuggestion } from "@/types/tenders/api";

interface Props {
  categories: CategoryMaster[];
  tenders: Tender[];
  suggestions: TenderSuggestion[];
  filters: TenderQueryParams;
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  loading: boolean;
  isAdmin?: boolean;
  onFiltersChange: (next: TenderQueryParams) => void;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
  onOpenDetail: (tender: Tender) => void;
  onOpenAskAi: (tender: Tender) => void;
  onOpenUpload: () => void;
  onCompareSelected?: (idA: string, idB: string) => void;
  onLiveFeedSynced: () => Promise<void>;
}

const PORTAL_SOURCES = [
  { slug: "", label: "All Portals" },
  { slug: "dcsem", label: "DCSEM" },
  { slug: "gem", label: "GeM (gem.gov.in)" },
  { slug: "eprocure-cppp", label: "CPPP (eprocure.gov.in)" },
  { slug: "mahatenders", label: "MahaTenders" },
  { slug: "ireps", label: "Railways (IREPS)" },
  { slug: "nhai", label: "NHAI Highways" },
  { slug: "uploaded-pdf", label: "My Uploaded PDFs" },
];

const STATUS_TABS = [
  { value: "", label: "All Tenders" },
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
];

export function TendersDiscoveryView({
  categories,
  tenders,
  suggestions,
  filters,
  page,
  pageSize,
  total,
  totalPages,
  loading,
  isAdmin = false,
  onFiltersChange,
  onPageChange,
  onPageSizeChange,
  onOpenDetail,
  onOpenAskAi,
  onOpenUpload,
  onCompareSelected,
  onLiveFeedSynced,
}: Props) {
  const [compareIds, setCompareIds] = useState<string[]>([]);

  function toggleCompare(id: string) {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  }
  const pageNumbers: Array<number | "ellipsis"> = [];
  if (totalPages <= 7) {
    for (let i = 1; i <= totalPages; i += 1) pageNumbers.push(i);
  } else {
    pageNumbers.push(1);
    if (page > 3) pageNumbers.push("ellipsis");
    for (let i = Math.max(2, page - 1); i <= Math.min(totalPages - 1, page + 1); i += 1) {
      pageNumbers.push(i);
    }
    if (page < totalPages - 2) pageNumbers.push("ellipsis");
    pageNumbers.push(totalPages);
  }
  const [syncingFeed, setSyncingFeed] = useState(false);
  const [syncNotice, setSyncNotice] = useState("");
  const [errMsg, setErrMsg] = useState("");
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [bulkJson, setBulkJson] = useState("");
  const [importing, setImporting] = useState(false);
  const [bulkError, setBulkError] = useState("");

  const suggestionScoreById = new Map<string, number>(
    suggestions.map((s) => [s.tender.id, s.score]),
  );

  async function handleRefreshLivePortals() {
    setSyncingFeed(true);
    setErrMsg("");
    setSyncNotice("");
    try {
      const res = await apiClient.syncLivePortals();
      await onLiveFeedSynced();
      setSyncNotice(
        `Configured portals synced (${res.crawled_portals} crawled, ${res.created} new, ${res.updated} updated).`,
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to sync configured portals");
    } finally {
      setSyncingFeed(false);
    }
  }

  async function handleBulkImport(e: FormEvent) {
    e.preventDefault();
    setBulkError("");
    let items: Array<Record<string, unknown>>;
    try {
      const parsed: unknown = JSON.parse(bulkJson);
      if (Array.isArray(parsed)) {
        items = parsed as Array<Record<string, unknown>>;
      } else if (
        parsed &&
        typeof parsed === "object" &&
        "items" in parsed &&
        Array.isArray((parsed as { items: unknown }).items)
      ) {
        items = (parsed as { items: Array<Record<string, unknown>> }).items;
      } else {
        setBulkError('JSON must be an array [...] or an object { "items": [...] }.');
        return;
      }
      if (items.length === 0) {
        setBulkError("Please provide at least one tender item.");
        return;
      }
    } catch {
      setBulkError("Invalid JSON format. Paste valid JSON and try again.");
      return;
    }

    setImporting(true);
    try {
      const res = await apiClient.bulkCreateTenders(items);
      setShowBulkModal(false);
      setBulkJson("");
      setSyncNotice(
        `Bulk import finished: ${res.created} created, ${res.updated} updated, ${res.failed} failed (of ${res.total}).`,
      );
      await onLiveFeedSynced();
    } catch (err) {
      setBulkError(err instanceof Error ? err.message : "Bulk import failed");
    } finally {
      setImporting(false);
    }
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader
        icon={<FileSearch size={20} />}
        title="Browse Tenders"
        subtitle="Filter government tenders by sector, portal, or deadline — or import tenders in bulk."
        actions={
          <>
            {isAdmin && (
              <>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<Upload size={14} />}
                  onClick={() => {
                    setBulkError("");
                    setShowBulkModal(true);
                  }}
                >
                  Import Bulk JSON
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  loading={syncingFeed}
                  leftIcon={<RefreshCw size={14} />}
                  onClick={() => void handleRefreshLivePortals()}
                >
                  {syncingFeed ? "Syncing..." : "Sync Portals"}
                </Button>
              </>
            )}
            {onCompareSelected && compareIds.length === 2 && (
              <Button
                variant="primary"
                size="sm"
                onClick={() => onCompareSelected(compareIds[0], compareIds[1])}
              >
                Compare Selected (2)
              </Button>
            )}
            <Button
              variant="accent"
              size="sm"
              leftIcon={<FileUp size={14} />}
              onClick={onOpenUpload}
            >
              Upload PDF
            </Button>
          </>
        }
      />

      {errMsg && <div className="notice-banner notice-error">{errMsg}</div>}
      {syncNotice && <div className="notice-banner notice-info">{syncNotice}</div>}

      <section className="card" style={{ padding: 16, display: "grid", gap: 14 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
            gap: 12,
            alignItems: "end",
          }}
        >
          <label className="field">
            Sector / Category
            <select
              value={filters.category ?? ""}
              onChange={(e) =>
                onFiltersChange({ ...filters, category: e.target.value || undefined, cursor: undefined })
              }
            >
              <option value="">All Sectors</option>
              {categories.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.display_name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Portal Source
            <select
              value={filters.portal_slug ?? ""}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  portal_slug: e.target.value || undefined,
                  cursor: undefined,
                })
              }
            >
              {PORTAL_SOURCES.map((p) => (
                <option key={p.slug} value={p.slug}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            State / Region
            <input
              value={filters.location_state ?? ""}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  location_state: e.target.value || undefined,
                  cursor: undefined,
                })
              }
              placeholder="e.g. Maharashtra"
            />
          </label>

          <label className="field">
            Max EMD (INR)
            <input
              type="number"
              min={0}
              value={filters.max_emd ?? ""}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  max_emd: e.target.value ? Number(e.target.value) : undefined,
                  cursor: undefined,
                })
              }
              placeholder="e.g. 100000"
            />
          </label>

          <label className="field">
            Deadline From
            <input
              type="date"
              value={filters.deadline_from ?? ""}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  deadline_from: e.target.value || undefined,
                  cursor: undefined,
                })
              }
            />
          </label>

          <label className="field">
            Deadline To
            <input
              type="date"
              value={filters.deadline_to ?? ""}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  deadline_to: e.target.value || undefined,
                  cursor: undefined,
                })
              }
            />
          </label>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            borderTop: "1px solid #ebf1f0",
            paddingTop: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
            <div className="status-tabs">
              {STATUS_TABS.map((tab) => {
                const isActive = (filters.status ?? "") === tab.value;
                return (
                  <button
                    key={tab.value || "all"}
                    type="button"
                    className={`status-tab ${isActive ? "active" : ""}`}
                    onClick={() =>
                      onFiltersChange({
                        ...filters,
                        status: tab.value || undefined,
                        cursor: undefined,
                      })
                    }
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: "#08242b" }}>
              <input
                type="checkbox"
                checked={Boolean(filters.msme_exempt)}
                onChange={(e) =>
                  onFiltersChange({
                    ...filters,
                    msme_exempt: e.target.checked ? true : undefined,
                    cursor: undefined,
                  })
                }
              />
              <strong>MSME EMD Exempt Only</strong>
            </label>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <select
              aria-label="Sort tenders"
              value={filters.sort ?? "recent"}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  sort: e.target.value as "recent" | "closing_soon",
                  cursor: undefined,
                })
              }
              style={{
                border: "1px solid #cde0dc",
                borderRadius: 999,
                padding: "6px 12px",
                background: "#ffffff",
                color: "#08242b",
                fontSize: 12.5,
                fontWeight: 600,
              }}
            >
              <option value="recent">Newest First</option>
              <option value="closing_soon">Closing Soon</option>
            </select>

            <button
              type="button"
              onClick={() => onFiltersChange({ page_size: pageSize })}
              style={{
                border: 0,
                background: "none",
                color: "#08695c",
                fontSize: 12.5,
                fontWeight: 600,
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
                cursor: "pointer",
              }}
            >
              <RotateCcw size={13} /> Clear All
            </button>

            <span style={{ fontSize: 12.5, color: "#5c7076" }}>
              Showing <strong>{tenders.length}</strong> of <strong>{total}</strong> tender(s)
              {filters.q ? ` matching "${filters.q}"` : ""}
            </span>
          </div>
        </div>
      </section>

      {suggestions[0] && !filters.q && (
        <div
          className="card"
          style={{
            background: "#eef6f4",
            borderColor: "#b5ddd4",
            padding: 14,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "#08695c", fontWeight: 700 }}>
              <Sparkles size={14} /> Top Personalized Match ({suggestions[0].score}% Compatibility)
            </div>
            <strong style={{ fontSize: 15, display: "block", marginTop: 4 }}>
              {suggestions[0].tender.title}
            </strong>
            <span style={{ fontSize: 12, color: "#4b6369" }}>{suggestions[0].reason}</span>
          </div>
          <Button
            variant="primary"
            size="sm"
            rightIcon={<ArrowRight size={14} />}
            onClick={() => onOpenDetail(suggestions[0].tender)}
          >
            View Details
          </Button>
        </div>
      )}

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", minWidth: 880 }}>
            <thead>
              <tr style={{ background: "#f4f8f7", borderBottom: "1px solid #dfece9" }}>
                {onCompareSelected && (
                  <th style={{ textAlign: "center", padding: "11px 8px 11px 14px", fontSize: 11, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", width: 42 }}>
                    Cmp
                  </th>
                )}
                <th style={{ textAlign: "left", padding: "11px 16px", fontSize: 11.5, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                  Tender & Authority
                </th>
                <th style={{ textAlign: "left", padding: "11px 14px", fontSize: 11.5, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", letterSpacing: "0.04em", width: 290 }}>
                  Sector & Badges
                </th>
                <th style={{ textAlign: "right", padding: "11px 14px", fontSize: 11.5, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", letterSpacing: "0.04em", whiteSpace: "nowrap", width: 120 }}>
                  Est. Value
                </th>
                <th style={{ textAlign: "right", padding: "11px 14px", fontSize: 11.5, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", letterSpacing: "0.04em", whiteSpace: "nowrap", width: 115 }}>
                  Due Date
                </th>
                <th style={{ textAlign: "right", padding: "11px 16px", fontSize: 11.5, fontWeight: 700, color: "#4b6369", textTransform: "uppercase", letterSpacing: "0.04em", whiteSpace: "nowrap", width: 235 }}>
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {tenders.map((t) => {
                const matchScore = suggestionScoreById.get(t.id);
                return (
                  <tr
                    key={t.id}
                    style={{ borderBottom: "1px solid #ebf1f0" }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.background = "#f9fcfb";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.background = "transparent";
                    }}
                  >
                    {onCompareSelected && (
                      <td style={{ padding: "14px 8px 14px 14px", textAlign: "center", verticalAlign: "middle" }}>
                        <input
                          type="checkbox"
                          aria-label={`Select ${t.title} for comparison`}
                          checked={compareIds.includes(t.id)}
                          onChange={() => toggleCompare(t.id)}
                        />
                      </td>
                    )}
                    <td style={{ padding: "14px 16px", verticalAlign: "middle" }}>
                      <div style={{ fontWeight: 600, fontSize: 14, color: "#08242b", lineHeight: 1.4 }}>
                        {t.title}
                      </div>
                      <div style={{ fontSize: 12, color: "#5c7076", marginTop: 3 }}>
                        {t.issuing_authority || t.portal_slug} ·{" "}
                        <span className="mono">{t.reference_number}</span>
                      </div>
                    </td>

                    <td style={{ padding: "14px 14px", verticalAlign: "middle" }}>
                      <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
                        <span className="pill pill-blue">{formatCategoryLabel(t.category)}</span>
                        <span className={`pill ${t.status === "open" ? "pill-emerald" : "pill-slate"}`}>
                          {t.status.toUpperCase()}
                        </span>
                        <span className="pill pill-slate mono">{t.portal_slug}</span>
                        {t.location_state && (
                          <span className="pill pill-slate" style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
                            <MapPin size={10} /> {t.location_state}
                          </span>
                        )}
                        {t.is_msme_exempt && (
                          <span className="pill pill-amber">MSME Exempt</span>
                        )}
                        {matchScore != null && matchScore > 0 && (
                          <span className="pill pill-emerald mono">{matchScore}% Match</span>
                        )}
                      </div>
                    </td>

                    <td style={{ padding: "14px 14px", verticalAlign: "middle", textAlign: "right", whiteSpace: "nowrap" }}>
                      <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, color: "#08242b" }}>
                        {t.estimated_value_inr != null ? formatInrCompact(t.estimated_value_inr) : "—"}
                      </span>
                    </td>

                    <td style={{ padding: "14px 14px", verticalAlign: "middle", textAlign: "right", whiteSpace: "nowrap" }}>
                      <strong className="mono" style={{ fontSize: 12.5, color: "#08242b" }}>
                        {formatShortDate(t.deadline_at)}
                      </strong>
                    </td>

                    <td style={{ padding: "14px 16px", verticalAlign: "middle", textAlign: "right", whiteSpace: "nowrap" }}>
                      <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <AiButton size="sm" onClick={() => onOpenAskAi(t)}>
                          Ask AI
                        </AiButton>
                        <Button
                          variant="primary"
                          size="sm"
                          rightIcon={<ArrowRight size={14} />}
                          onClick={() => onOpenDetail(t)}
                        >
                          View Details
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          {!tenders.length && !loading && (
            <div style={{ padding: 36, textAlign: "center", color: "#5c7076" }}>
              <p style={{ margin: "0 0 12px", fontSize: 14 }}>
                No tenders match these filters yet.
              </p>
              <div style={{ display: "flex", gap: 10, justifyContent: "center", flexWrap: "wrap" }}>
                {isAdmin && (
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={<Upload size={14} />}
                    onClick={() => setShowBulkModal(true)}
                  >
                    Import Bulk JSON
                  </Button>
                )}
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<FileUp size={14} />}
                  onClick={onOpenUpload}
                >
                  Upload PDF
                </Button>
              </div>
            </div>
          )}
        </div>

        <div
          style={{
            padding: "14px 18px",
            borderTop: "1px solid #ebf1f0",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <label style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 12.5, color: "#5c7076" }}>
            Rows per page
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              style={{
                border: "1px solid #cde0dc",
                borderRadius: 8,
                padding: "4px 8px",
                background: "#ffffff",
                color: "#08242b",
                fontSize: 12.5,
              }}
            >
              {[5, 10, 20, 50].map((sz) => (
                <option key={sz} value={sz}>
                  {sz}
                </option>
              ))}
            </select>
          </label>

          <Pagination style={{ width: "auto", margin: 0 }}>
            <PaginationContent>
              <PaginationItem>
                <PaginationPrevious
                  href={`#page-${Math.max(1, page - 1)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    if (page > 1) onPageChange(page - 1);
                  }}
                />
              </PaginationItem>

              {pageNumbers.map((num, idx) =>
                num === "ellipsis" ? (
                  <PaginationItem key={`ellipsis-${idx}`}>
                    <PaginationEllipsis />
                  </PaginationItem>
                ) : (
                  <PaginationItem key={num}>
                    <PaginationLink
                      href={`#page-${num}`}
                      isActive={num === page}
                      onClick={(e) => {
                        e.preventDefault();
                        onPageChange(num);
                      }}
                    >
                      {num}
                    </PaginationLink>
                  </PaginationItem>
                ),
              )}

              <PaginationItem>
                <PaginationNext
                  href={`#page-${Math.min(totalPages, page + 1)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    if (page < totalPages) onPageChange(page + 1);
                  }}
                />
              </PaginationItem>
            </PaginationContent>
          </Pagination>

          <span className="mono" style={{ fontSize: 12, color: "#5c7076" }}>
            Page {page} of {totalPages}
          </span>
        </div>
      </div>

      {showBulkModal && (
        <div className="modal-backdrop" onClick={() => setShowBulkModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 18, color: "#08242b" }}>Import Tenders (Bulk JSON)</h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setShowBulkModal(false)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ margin: "0 0 12px", fontSize: 13, color: "#5c7076" }}>
              Paste a JSON array <code>[...]</code> or <code>{'{ "items": [...] }'}</code> to upload
              up to 500 tenders via <code>POST /api/v1/tenders/bulk</code>.
            </p>
            {bulkError && <div className="notice-banner notice-error" style={{ marginBottom: 10 }}>{bulkError}</div>}
            <form onSubmit={handleBulkImport} style={{ display: "grid", gap: 12 }}>
              <textarea
                rows={12}
                required
                value={bulkJson}
                onChange={(e) => setBulkJson(e.target.value)}
                placeholder={'{\n  "items": [\n    {\n      "portal_slug": "dcsem",\n      "title": "...",\n      "reference_number": "...",\n      "tender_url": "https://..."\n    }\n  ]\n}'}
                className="mono"
                style={{
                  width: "100%",
                  border: "1px solid #cbd5e1",
                  borderRadius: 10,
                  padding: 12,
                  fontSize: 12,
                }}
              />
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <Button
                  variant="secondary"
                  size="sm"
                  type="button"
                  onClick={() => setShowBulkModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  loading={importing}
                  leftIcon={<Upload size={14} />}
                  type="submit"
                >
                  {importing ? "Importing..." : "Upload to Database"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
