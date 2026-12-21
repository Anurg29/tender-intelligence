import { useState } from "react";
import { FileUp, Filter, MapPin, RefreshCw, RotateCcw, Sparkles } from "lucide-react";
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
  onOpenUpload: () => void;
  onLiveFeedSynced: () => Promise<void>;
}

const PORTAL_SOURCES = [
  { slug: "", label: "All Portals" },
  { slug: "gem", label: "GeM (gem.gov.in)" },
  { slug: "eprocure-cppp", label: "CPPP (eprocure.gov.in)" },
  { slug: "mahatenders", label: "MahaTenders" },
  { slug: "ireps", label: "Railways (IREPS)" },
  { slug: "nhai", label: "NHAI Highways" },
  { slug: "uploaded-pdf", label: "My Uploaded PDFs" },
];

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
  onOpenUpload,
  onLiveFeedSynced,
}: Props) {
  const [syncingFeed, setSyncingFeed] = useState(false);
  const [syncNotice, setSyncNotice] = useState("");
  const [errMsg, setErrMsg] = useState("");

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
        `Live portal feed refreshed (${res.feed_count} tenders across GeM, CPPP, MahaTenders, IREPS & NHAI; ${res.created} new, ${res.updated} updated).`,
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to refresh live portal feed");
    } finally {
      setSyncingFeed(false);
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
          <h1 style={{ margin: 0, fontSize: 24, color: "#08242b" }}>
            Live Portal Tender Discovery
          </h1>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
            Browse aggregated GeM, CPPP &amp; State portal tenders or upload your own NIT/RFP PDF
            for instant analysis.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            type="button"
            disabled={syncingFeed}
            onClick={() => void handleRefreshLivePortals()}
          >
            <RefreshCw size={15} /> {syncingFeed ? "Syncing Portals..." : "Refresh Live Portals"}
          </button>
          <button className="btn btn-primary" type="button" onClick={onOpenUpload}>
            <FileUp size={15} /> Upload Tender PDF
          </button>
        </div>
      </div>

      {errMsg && <div className="notice-banner notice-error">{errMsg}</div>}
      {syncNotice && <div className="notice-banner notice-info">{syncNotice}</div>}

      <div className="split-search">
        <aside className="card" style={{ padding: 18, display: "grid", gap: 16, alignSelf: "start" }}>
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
                color: "#08695c",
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
                <option key={p.slug || "all"} value={p.slug}>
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

        <div style={{ display: "grid", gap: 14 }}>
          {suggestions.length > 0 && (
            <div className="card" style={{ background: "#eef6f4", borderColor: "#b5ddd4" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  fontWeight: 700,
                  fontSize: 13,
                  color: "#08695c",
                  marginBottom: 8,
                }}
              >
                <Sparkles size={15} /> Top Personalized Match ({suggestions[0].score}% Compatibility)
              </div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                  flexWrap: "wrap",
                }}
              >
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
                  Inspect Tender Info →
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
              <strong>Live Tender Results ({tenders.length})</strong>
              {loading && <span style={{ fontSize: 12, color: "#64748b" }}>Refreshing...</span>}
            </div>

            <div style={{ display: "grid" }}>
              {tenders.map((t) => {
                const matchScore = suggestionScoreById.get(t.id);
                return (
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
                      <h3 style={{ margin: "0 0 6px", fontSize: 16, color: "#08242b" }}>{t.title}</h3>
                      <div style={{ fontSize: 13, color: "#64748b", marginBottom: 8 }}>
                        {t.issuing_authority || t.portal_slug} ·{" "}
                        <span className="mono">{t.reference_number}</span>
                      </div>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <span className="pill pill-blue">{formatCategoryLabel(t.category)}</span>
                        <span className="pill pill-slate mono">{t.portal_slug}</span>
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
                        {matchScore !== undefined && (
                          <span className="pill pill-emerald mono">{matchScore}% Match</span>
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
                        Tender Info →
                      </button>
                    </div>
                  </article>
                );
              })}
              {!tenders.length && (
                <div style={{ padding: 28, textAlign: "center", color: "#64748b" }}>
                  No tenders matched your filters. Click <strong>Refresh Live Portals</strong> or{" "}
                  <strong>Upload Tender PDF</strong> above.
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
