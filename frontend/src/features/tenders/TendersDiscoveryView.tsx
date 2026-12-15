import { FormEvent, useState } from "react";
import { Filter, MapPin, Plus, RotateCcw, Sparkles } from "lucide-react";
import { apiClient, type TenderQueryParams } from "../../lib/api-client";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "../../lib/formatters";
import type { CategoryMaster, Tender, TenderSuggestion } from "../../types/api";

interface Props {
  categories: CategoryMaster[];
  tenders: Tender[];
  suggestions: TenderSuggestion[];
  filters: TenderQueryParams;
  hasMore: boolean;
  loading: boolean;
  onFiltersChange: (next: TenderQueryParams) => void;
  onLoadMore: () => void;
  onOpenDetail: (tender: Tender) => void;
  onTenderCreated: (tender: Tender) => void;
}

export function TendersDiscoveryView({
  categories,
  tenders,
  suggestions,
  filters,
  hasMore,
  loading,
  onFiltersChange,
  onLoadMore,
  onOpenDetail,
  onTenderCreated,
}: Props) {
  const [showAdd, setShowAdd] = useState(false);
  const [title, setTitle] = useState("");
  const [authority, setAuthority] = useState("");
  const [stateName, setStateName] = useState("Maharashtra");
  const [category, setCategory] = useState("");
  const [estValue, setEstValue] = useState("");
  const [emdAmount, setEmdAmount] = useState("");
  const [msmeExempt, setMsmeExempt] = useState(false);
  const [tenderUrl, setTenderUrl] = useState("");
  const [refNo, setRefNo] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errMsg, setErrMsg] = useState("");

  async function handleCreateTender(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrMsg("");
    try {
      const created = await apiClient.createTender({
        portal_slug: "manual-portal",
        category: category || undefined,
        location_state: stateName.trim() || undefined,
        estimated_value_inr: estValue ? Number(estValue) : undefined,
        emd_amount_inr: emdAmount ? Number(emdAmount) : undefined,
        is_msme_exempt: msmeExempt,
        title: title.trim(),
        issuing_authority: authority.trim() || undefined,
        reference_number: refNo.trim() || undefined,
        tender_url: tenderUrl.trim(),
      });
      setShowAdd(false);
      setTitle("");
      setTenderUrl("");
      setRefNo("");
      onTenderCreated(created);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to save tender");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 12,
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: 24, color: "#0f1e3e" }}>
            All-Category Tender Discovery
          </h1>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
            Filter government &amp; PSU tenders by business sector, MSME EMD waiver, state &amp;
            budget.
          </p>
        </div>
        <button className="btn btn-primary" type="button" onClick={() => setShowAdd((v) => !v)}>
          <Plus size={16} /> {showAdd ? "Close Form" : "Add / Import Tender"}
        </button>
      </div>

      {showAdd && (
        <form className="card form-grid" onSubmit={handleCreateTender}>
          <div style={{ gridColumn: "1 / -1" }}>
            <h3 style={{ margin: "0 0 4px" }}>Import Tender Notice</h3>
            <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
              Auto-classifies sector using DB <span className="mono">category_master</span>{" "}
              keywords if category is left blank.
            </p>
          </div>
          {errMsg && (
            <div className="notice-banner notice-error" style={{ gridColumn: "1 / -1" }}>
              {errMsg}
            </div>
          )}
          <label className="field full">
            Tender Title *
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Supply & Installation of Solar Rooftop System"
            />
          </label>
          <label className="field">
            Tender Source URL *
            <input
              required
              type="url"
              value={tenderUrl}
              onChange={(e) => setTenderUrl(e.target.value)}
              placeholder="https://eprocure.gov.in/tender/1234"
            />
          </label>
          <label className="field">
            Reference Number
            <input
              value={refNo}
              onChange={(e) => setRefNo(e.target.value)}
              placeholder="PWD-2026-SOL-01"
            />
          </label>
          <label className="field">
            Issuing Authority
            <input
              value={authority}
              onChange={(e) => setAuthority(e.target.value)}
              placeholder="Maharashtra PWD Electrical"
            />
          </label>
          <label className="field">
            Category (auto if blank)
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">Auto-detect from Title</option>
              {categories.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            State / Location
            <input value={stateName} onChange={(e) => setStateName(e.target.value)} />
          </label>
          <label className="field">
            Estimated Value (INR)
            <input
              type="number"
              min={0}
              value={estValue}
              onChange={(e) => setEstValue(e.target.value)}
              placeholder="2500000"
            />
          </label>
          <label className="field">
            EMD Amount (INR)
            <input
              type="number"
              min={0}
              value={emdAmount}
              onChange={(e) => setEmdAmount(e.target.value)}
              placeholder="50000"
            />
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={msmeExempt}
              onChange={(e) => setMsmeExempt(e.target.checked)}
            />
            <strong>MSME / Udyam EMD Exemption Applicable</strong>
          </label>
          <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
            <button className="btn btn-primary" disabled={submitting} type="submit">
              {submitting ? "Saving..." : "Save Tender"}
            </button>
          </div>
        </form>
      )}

      <div className="split-search">
        {/* Filter Sidebar matching Screenshot 2 */}
        <aside className="card" style={{ padding: 18, display: "grid", gap: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 15 }}>
              <Filter size={15} /> Filters
            </strong>
            <button
              type="button"
              onClick={() => onFiltersChange({ limit: 20 })}
              style={{
                border: 0,
                background: "none",
                color: "#1e40af",
                fontSize: 12,
                fontWeight: 600,
                display: "flex",
                alignItems: "center",
                gap: 4,
              }}
            >
              <RotateCcw size={12} /> Clear All
            </button>
          </div>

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

          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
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
            <span>MSME EMD Exempt Only</span>
          </label>
        </aside>

        {/* Results Column */}
        <div style={{ display: "grid", gap: 14 }}>
          {suggestions.length > 0 && (
            <div className="card" style={{ background: "#eff6ff", borderColor: "#bfdbfe" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  fontWeight: 700,
                  fontSize: 13,
                  color: "#1e40af",
                  marginBottom: 8,
                }}
              >
                <Sparkles size={15} /> Top Personalized Match
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{suggestions[0].tender.title}</strong>
                  <div style={{ fontSize: 12, color: "#334155", marginTop: 2 }}>
                    {suggestions[0].reason}
                  </div>
                </div>
                <button
                  className="btn btn-primary"
                  type="button"
                  onClick={() => onOpenDetail(suggestions[0].tender)}
                >
                  Inspect Match →
                </button>
              </div>
            </div>
          )}

          <div className="card" style={{ padding: 0, overflow: "hidden" }}>
            <div
              style={{
                padding: "14px 18px",
                borderBottom: "1px solid #e2e8f0",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <strong>Search Results ({tenders.length} loaded)</strong>
              {loading && <span style={{ fontSize: 12, color: "#64748b" }}>Refreshing...</span>}
            </div>

            <div style={{ display: "grid" }}>
              {tenders.map((t) => (
                <article
                  key={t.id}
                  style={{
                    padding: "16px 18px",
                    borderBottom: "1px solid #f1f5f9",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 16,
                    flexWrap: "wrap",
                  }}
                >
                  <div style={{ minWidth: 240, flex: 1 }}>
                    <h3 style={{ margin: "0 0 6px", fontSize: 16, color: "#0f1e3e" }}>{t.title}</h3>
                    <div style={{ fontSize: 13, color: "#64748b", marginBottom: 8 }}>
                      {t.issuing_authority || t.portal_slug} ·{" "}
                      <span className="mono">{t.reference_number}</span>
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <span className="pill pill-blue">{formatCategoryLabel(t.category)}</span>
                      {t.location_state && (
                        <span className="pill pill-slate">
                          <MapPin size={12} /> {t.location_state}
                        </span>
                      )}
                      {t.is_msme_exempt && <span className="pill pill-emerald">MSME Exempt</span>}
                      {t.estimated_value_inr && (
                        <span className="pill pill-slate mono">
                          Est: {formatInrCompact(t.estimated_value_inr)}
                        </span>
                      )}
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
                    <div style={{ textAlign: "right" }}>
                      <div style={{ fontSize: 11, color: "#64748b" }}>Due Date</div>
                      <strong style={{ fontSize: 13 }}>{formatShortDate(t.deadline_at)}</strong>
                    </div>
                    <button
                      className="btn btn-primary"
                      type="button"
                      onClick={() => onOpenDetail(t)}
                    >
                      View Details →
                    </button>
                  </div>
                </article>
              ))}
              {!tenders.length && (
                <div style={{ padding: 28, textAlign: "center", color: "#64748b" }}>
                  No tenders matched your filters. Clear filters or import a tender notice above.
                </div>
              )}
            </div>

            {hasMore && (
              <div style={{ padding: 14, textAlign: "center" }}>
                <button className="btn btn-secondary" type="button" onClick={onLoadMore}>
                  Load More Tenders
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
