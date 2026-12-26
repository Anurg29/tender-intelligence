"use client";

import {
  BarChart3,
  BellRing,
  CalendarClock,
  CheckCircle2,
  Globe,
  IndianRupee,
  ShieldCheck,
} from "lucide-react";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { formatCategoryLabel, formatShortDate } from "@/lib/services/tenders/formatters";
import type { AlertItem, TenderSummary } from "@/types/tenders/api";

interface AnalyticsProps {
  summary: TenderSummary | null;
}

const DONUT_COLORS = ["#0a6e62", "#0ea5e9", "#f59e0b", "#10b981", "#6366f1", "#64748b"];

export function AnalyticsView({ summary }: AnalyticsProps) {
  const categories = [...(summary?.by_category ?? [])].sort((a, b) => b.total - a.total);
  const totalTenders = summary?.total_tenders ?? 0;
  const maxBracket = Math.max(1, ...(summary?.by_budget_bracket?.map((b) => b.total) ?? [1]));
  const msmeShare =
    totalTenders > 0 ? Math.round(((summary?.msme_exempt_count ?? 0) / totalTenders) * 100) : 0;

  // Build SVG donut segments strictly from real backend category counts
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  const topSegments = categories.slice(0, 5);
  const otherTotal = categories.slice(5).reduce((acc, c) => acc + c.total, 0);
  const donutData =
    otherTotal > 0
      ? [...topSegments.map((c) => ({ label: formatCategoryLabel(c.category), total: c.total })), { label: "Others", total: otherTotal }]
      : topSegments.map((c) => ({ label: formatCategoryLabel(c.category), total: c.total }));
  const donutSum = donutData.reduce((acc, d) => acc + d.total, 0) || 1;
  const topCategory = categories[0] ?? null;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader
        icon={<BarChart3 size={20} />}
        title="Procurement Sector & Value Intelligence"
        subtitle="Live insights across sectors, budget brackets, MSME waivers, and portal sources."
      />

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#e6f4f0", color: "#08695c" }}>
            <BarChart3 size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Active Tenders</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {summary?.open_count ?? 0} / {totalTenders}
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#dcfce7", color: "#15803d" }}>
            <ShieldCheck size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>MSME Share</div>
            <strong className="mono" style={{ fontSize: 22, color: "#15803d" }}>
              {msmeShare}% ({summary?.msme_exempt_count ?? 0})
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#fef0c7", color: "#b45309" }}>
            <CalendarClock size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Closing in 7 Days</div>
            <strong className="mono" style={{ fontSize: 22, color: "#b45309" }}>
              {summary?.closing_within_7_days ?? 0}
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#e0f2fe", color: "#0369a1" }}>
            <Globe size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Tracked Portals</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {summary?.by_portal.length ?? 0}
            </strong>
          </div>
        </div>
      </div>

      <div className="detail-grid-2">
        <div className="card">
          <strong style={{ display: "block", fontSize: 15, marginBottom: 16, color: "#08242b" }}>
            Sectors Distribution
          </strong>
          {donutData.length > 0 ? (
            <div style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
              <svg width={156} height={156} viewBox="0 0 156 156" aria-label="Sectors distribution chart">
                <circle cx={78} cy={78} r={radius} fill="none" stroke="#ebf2f0" strokeWidth={22} />
                {donutData.map((seg, i) => {
                  const pct = seg.total / donutSum;
                  const dash = pct * circumference;
                  const node = (
                    <circle
                      key={seg.label}
                      cx={78}
                      cy={78}
                      r={radius}
                      fill="none"
                      stroke={DONUT_COLORS[i % DONUT_COLORS.length]}
                      strokeWidth={22}
                      strokeDasharray={`${dash} ${circumference - dash}`}
                      strokeDashoffset={-offset}
                      transform="rotate(-90 78 78)"
                    />
                  );
                  offset += dash;
                  return node;
                })}
                <text x={78} y={74} textAnchor="middle" fontSize={24} fontWeight={700} fill="#08242b">
                  {totalTenders}
                </text>
                <text x={78} y={94} textAnchor="middle" fontSize={11} fill="#5c7076">
                  Tenders
                </text>
              </svg>

              <div style={{ display: "grid", gap: 10, flex: 1, minWidth: 180 }}>
                {donutData.map((seg, i) => {
                  const pct = Math.round((seg.total / donutSum) * 100);
                  return (
                    <div
                      key={seg.label}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        fontSize: 13,
                        gap: 10,
                      }}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <span
                          style={{
                            width: 10,
                            height: 10,
                            borderRadius: 999,
                            background: DONUT_COLORS[i % DONUT_COLORS.length],
                            flexShrink: 0,
                          }}
                        />
                        {seg.label}
                      </span>
                      <strong className="mono">{pct}% ({seg.total})</strong>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <p style={{ color: "#5c7076", fontSize: 13, margin: 0 }}>
              No category metrics recorded yet.
            </p>
          )}
        </div>

        <div style={{ display: "grid", gap: 16 }}>
          <div className="card">
            <strong style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
              <IndianRupee size={17} color="#08695c" /> Top Budget Brackets
            </strong>
            <div style={{ display: "grid", gap: 12 }}>
              {(summary?.by_budget_bracket ?? []).map((b) => (
                <div key={b.bracket_key}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 13,
                      marginBottom: 4,
                    }}
                  >
                    <span>{b.label}</span>
                    <span className="mono" style={{ fontWeight: 600 }}>
                      {b.total} ({b.msme_exempt_count} MSME)
                    </span>
                  </div>
                  <div style={{ height: 9, borderRadius: 999, background: "#ebf2f0", overflow: "hidden" }}>
                    <div
                      style={{
                        width: `${Math.round((b.total / maxBracket) * 100)}%`,
                        height: "100%",
                        background: "linear-gradient(90deg, #08695c, #0ea5e9)",
                        borderRadius: 999,
                      }}
                    />
                  </div>
                </div>
              ))}
              {!(summary?.by_budget_bracket?.length ?? 0) && (
                <p style={{ color: "#5c7076", fontSize: 13, margin: 0 }}>
                  Budget distribution appears once tenders are indexed.
                </p>
              )}
            </div>
          </div>

          <div className="card">
            <strong style={{ display: "block", marginBottom: 12 }}>Breakdown by Portal Source</strong>
            <div style={{ display: "grid", gap: 8 }}>
              {(summary?.by_portal ?? []).map((p) => (
                <div
                  key={p.portal_slug}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    padding: "10px 12px",
                    borderRadius: 10,
                    background: "#f5faf9",
                    border: "1px solid #dce7e5",
                  }}
                >
                  <strong className="mono" style={{ fontSize: 13 }}>{p.portal_slug}</strong>
                  <span className="mono" style={{ fontSize: 13, color: "#4b6369" }}>
                    {p.open_count} open / {p.total} total
                  </span>
                </div>
              ))}
              {!(summary?.by_portal.length ?? 0) && (
                <p style={{ color: "#5c7076", fontSize: 13, margin: 0 }}>No portal counts recorded yet.</p>
              )}
            </div>
          </div>
        </div>
      </div>

      {topCategory && (
        <div
          className="card"
          style={{
            background: "#f0fdf4",
            borderColor: "#bbf7d0",
            padding: "12px 18px",
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontSize: 13.5,
            color: "#166534",
          }}
        >
          <CheckCircle2 size={17} />
          <span>
            <strong>Insight:</strong> {formatCategoryLabel(topCategory.category)} currently has the
            highest tender activity ({topCategory.total} of {totalTenders} tenders).
          </span>
        </div>
      )}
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
      <PageHeader
        icon={<BellRing size={20} />}
        title="Deadline & Corrigendum Alerts"
        subtitle="Tenders closing within 7 days and recent document or portal updates."
      />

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
              background: al.severity === "warning" ? "#fffbeb" : "#f5faf9",
              border: `1px solid ${al.severity === "warning" ? "#fde68a" : "#dce7e5"}`,
            }}
          >
            <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
              {al.kind === "deadline" ? (
                <CalendarClock size={18} color="#d97706" />
              ) : (
                <BellRing size={18} color="#08695c" />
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
                Open Tender ?
              </button>
            )}
          </div>
        ))}
        {!alerts.length && (
          <p style={{ margin: 0, color: "#5c7076", fontSize: 13 }}>
            No urgent deadlines or sync updates right now.
          </p>
        )}
      </div>
    </div>
  );
}
