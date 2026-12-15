import { BarChart3, BellRing, CalendarClock } from "lucide-react";
import { formatCategoryLabel, formatShortDate } from "../../lib/formatters";
import type { AlertItem, TenderSummary } from "../../types/api";

interface AnalyticsProps {
  summary: TenderSummary | null;
}

export function AnalyticsView({ summary }: AnalyticsProps) {
  const maxCat = Math.max(1, ...(summary?.by_category.map((c) => c.total) ?? [1]));

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#0f1e3e" }}>
          Procurement Sector Analytics
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          Live SQL aggregates from <span className="mono">GET /api/v1/tenders/summary</span>.
        </p>
      </div>

      <div className="detail-grid-2">
        <div className="card">
          <strong style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
            <BarChart3 size={17} color="#1e40af" /> Tenders by Category
          </strong>
          <div style={{ display: "grid", gap: 12 }}>
            {(summary?.by_category ?? []).map((row) => (
              <div key={row.category}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: 13,
                    marginBottom: 4,
                  }}
                >
                  <span>{formatCategoryLabel(row.category)}</span>
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {row.total} ({row.msme_exempt_count} MSME exempt)
                  </span>
                </div>
                <div
                  style={{
                    height: 9,
                    borderRadius: 999,
                    background: "#f1f5f9",
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      width: `${Math.round((row.total / maxCat) * 100)}%`,
                      height: "100%",
                      background: "linear-gradient(90deg, #1e40af, #4f46e5)",
                    }}
                  />
                </div>
              </div>
            ))}
            {!(summary?.by_category.length ?? 0) && (
              <p style={{ color: "#64748b", fontSize: 13 }}>No category metrics recorded yet.</p>
            )}
          </div>
        </div>

        <div className="card">
          <strong style={{ display: "block", marginBottom: 14 }}>Breakdown by Portal Source</strong>
          <div style={{ display: "grid", gap: 10 }}>
            {(summary?.by_portal ?? []).map((p) => (
              <div
                key={p.portal_slug}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  padding: 12,
                  borderRadius: 10,
                  background: "#f8fafc",
                  border: "1px solid #e2e8f0",
                }}
              >
                <strong>{p.portal_slug}</strong>
                <span className="mono" style={{ fontSize: 13 }}>
                  {p.open_count} open / {p.total} total
                </span>
              </div>
            ))}
            {!(summary?.by_portal.length ?? 0) && (
              <p style={{ color: "#64748b", fontSize: 13 }}>No portal counts recorded yet.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

interface AlertsProps {
  alerts: AlertItem[];
  onOpenTenderId: (tenderId: string) => void;
}

export function AlertsView({ alerts, onOpenTenderId }: AlertsProps) {
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#0f1e3e" }}>
          Deadline &amp; Corrigendum Alerts
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          Tenders closing within 7 days and recent document/sync updates.
        </p>
      </div>

      <div className="card" style={{ display: "grid", gap: 10 }}>
        {alerts.map((al) => (
          <div
            key={al.id}
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 12,
              padding: 14,
              borderRadius: 12,
              background: al.severity === "warning" ? "#fffbeb" : "#f8fafc",
              border: `1px solid ${al.severity === "warning" ? "#fde68a" : "#e2e8f0"}`,
            }}
          >
            <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
              {al.kind === "deadline" ? (
                <CalendarClock size={18} color="#d97706" />
              ) : (
                <BellRing size={18} color="#1e40af" />
              )}
              <div>
                <strong style={{ fontSize: 14 }}>{al.title}</strong>
                <div style={{ fontSize: 13, color: "#475569", marginTop: 2 }}>{al.detail}</div>
                <div className="mono" style={{ fontSize: 11, color: "#64748b", marginTop: 3 }}>
                  {formatShortDate(al.created_at)}
                </div>
              </div>
            </div>
            {al.tender_id && (
              <button
                className="btn btn-secondary"
                type="button"
                onClick={() => onOpenTenderId(al.tender_id!)}
              >
                Open Tender →
              </button>
            )}
          </div>
        ))}
        {!alerts.length && (
          <p style={{ margin: 0, color: "#64748b", fontSize: 13 }}>
            No urgent deadlines or sync updates right now.
          </p>
        )}
      </div>
    </div>
  );
}
