"use client";

import { useParams, useRouter } from "next/navigation";
import { FormEvent, useMemo, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  Bot,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  Clock,
  FileCheck2,
  FileText,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
  Star,
  Target,
  TrendingUp,
} from "lucide-react";
import { Button, StatusItem, useElapsedSeconds } from "@/components/ui";
import { apiClient } from "@/lib/api/tenders/api-client";
import {
  formatCategoryLabel,
  formatInrCompact,
  formatShortDate,
} from "@/lib/services/tenders/formatters";
import { computeVaultCompleteness } from "@/lib/services/tenders/vault-score";
import type {
  BidPacket,
  Organization,
  RagQueryResponse,
  Tender,
  TenderEligibility,
  TenderSuggestion,
  TenderSummary,
} from "@/types/tenders/api";

interface Props {
  userName?: string;
  org: Organization | null;
  summary: TenderSummary | null;
  tenders: Tender[];
  suggestions: TenderSuggestion[];
  selectedTender: Tender | null;
  eligibility: TenderEligibility | null;
  bidPacket: BidPacket | null;
  onSelectTender: (tender: Tender) => void;
  onOpenTenderDetail: (tender: Tender, tab?: string) => void;
  onNavigate: (view: "tenders" | "upload" | "ask-ai" | "bid-builder" | "settings") => void;
}

type TableFilter = "all" | "best" | "closing" | "high" | "msme";

const AI_PROMPTS = [
  "Find tenders matching my profile",
  "Which tenders close this week?",
  "Analyze my eligibility",
  "Compare two tenders",
  "What documents are missing?",
];

function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const diff = new Date(iso).getTime() - Date.now();
  return Math.ceil(diff / (1000 * 60 * 60 * 24));
}

export function DashboardView({
  userName = "there",
  org,
  summary,
  tenders,
  suggestions,
  selectedTender,
  bidPacket,
  onSelectTender,
  onOpenTenderDetail,
  onNavigate,
}: Props) {
  const router = useRouter();
  const params = useParams<{ locale?: string }>();
  const locale = params?.locale || "en";

  const [tableFilter, setTableFilter] = useState<TableFilter>("all");
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [ragRes, setRagRes] = useState<RagQueryResponse | null>(null);
  const [ragError, setRagError] = useState("");
  const elapsed = useElapsedSeconds(asking);

  const active = selectedTender ?? suggestions[0]?.tender ?? tenders[0] ?? null;
  const firstName = userName.trim().split(/\s+/)[0] || "there";
  const vaultStats = computeVaultCompleteness(org);

  const openTenders = useMemo(() => tenders.filter((t) => t.status === "open"), [tenders]);
  const closedTenders = useMemo(() => tenders.filter((t) => t.status !== "open"), [tenders]);
  const totalTenders = summary?.total_tenders ?? tenders.length;

  const pipelineValueInr = useMemo(
    () => openTenders.reduce((sum, t) => sum + (t.estimated_value_inr ?? 0), 0),
    [openTenders],
  );

  const avgMatchScore = useMemo(() => {
    if (suggestions.length === 0) return vaultStats.score;
    const sum = suggestions.reduce((acc, s) => acc + s.score, 0);
    return Math.round(sum / suggestions.length);
  }, [suggestions, vaultStats.score]);

  const closingSoonList = useMemo(
    () =>
      openTenders
        .filter((t) => t.deadline_at)
        .sort((a, b) => new Date(a.deadline_at!).getTime() - new Date(b.deadline_at!).getTime()),
    [openTenders],
  );

  const closingSoon7 = useMemo(
    () =>
      closingSoonList.filter((t) => {
        const d = daysUntil(t.deadline_at);
        return d !== null && d <= 7;
      }).length,
    [closingSoonList],
  );

  const msmeExemptCount = useMemo(
    () => openTenders.filter((t) => t.is_msme_exempt).length,
    [openTenders],
  );

  // Monthly vertical bar chart (real tenders grouped by deadline/created month)
  const monthlyBars = useMemo(() => {
    const map = new Map<string, { label: string; value: number; count: number; sortKey: number }>();
    for (const t of tenders) {
      const rawDate = t.deadline_at || t.created_at;
      if (!rawDate) continue;
      const d = new Date(rawDate);
      if (Number.isNaN(d.getTime())) continue;
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
      const label = d.toLocaleString("en-IN", { month: "short" });
      const prev = map.get(key) ?? { label, value: 0, count: 0, sortKey: d.getFullYear() * 12 + d.getMonth() };
      prev.count += 1;
      prev.value += t.estimated_value_inr ?? 0;
      map.set(key, prev);
    }
    return Array.from(map.values())
      .sort((a, b) => a.sortKey - b.sortKey)
      .slice(-6);
  }, [tenders]);

  const maxBarVal = useMemo(
    () => Math.max(1, ...monthlyBars.map((b) => (b.value > 0 ? b.value : b.count))),
    [monthlyBars],
  );

  // Status Donut Chart (SVG stroke-dasharray)
  const statusSlices = useMemo(() => {
    const openOnly = Math.max(0, openTenders.length - closingSoon7);
    const total = Math.max(1, openOnly + closingSoon7 + closedTenders.length);
    return [
      { label: "Open", count: openOnly, pct: Math.round((openOnly / total) * 100), color: "#2563eb" },
      { label: "Closing Soon", count: closingSoon7, pct: Math.round((closingSoon7 / total) * 100), color: "#f59e0b" },
      { label: "Closed", count: closedTenders.length, pct: Math.round((closedTenders.length / total) * 100), color: "#64748b" },
    ];
  }, [openTenders.length, closingSoon7, closedTenders.length]);

  const donutTotal = Math.max(1, statusSlices.reduce((acc, s) => acc + s.count, 0));
  const donutRadius = 38;
  const donutCircumference = 2 * Math.PI * donutRadius;

  // Top Sectors
  const topSectors = useMemo(() => {
    const map = new Map<string, { label: string; count: number }>();
    for (const t of tenders) {
      const key = t.category || "other";
      const prev = map.get(key) ?? { label: formatCategoryLabel(key), count: 0 };
      prev.count += 1;
      map.set(key, prev);
    }
    const baseTotal = Math.max(1, tenders.length);
    return Array.from(map.values())
      .sort((a, b) => b.count - a.count)
      .slice(0, 5)
      .map((s) => ({ ...s, pct: Math.round((s.count / baseTotal) * 100) }));
  }, [tenders]);

  // Priority table with working filter pills
  const scoreMap = useMemo(
    () => new Map<string, number>(suggestions.map((s) => [s.tender.id, s.score])),
    [suggestions],
  );

  const filteredTableRows = useMemo(() => {
    const base =
      suggestions.length > 0
        ? suggestions.map((s) => s.tender)
        : openTenders;
    const rows = base.filter((t) => {
      if (tableFilter === "best") return (scoreMap.get(t.id) ?? 0) >= 40;
      if (tableFilter === "closing") {
        const d = daysUntil(t.deadline_at);
        return d !== null && d <= 7;
      }
      if (tableFilter === "high") return (t.estimated_value_inr ?? 0) >= 10_000_000;
      if (tableFilter === "msme") return Boolean(t.is_msme_exempt);
      return true;
    });
    return rows.slice(0, 6);
  }, [suggestions, openTenders, tableFilter, scoreMap]);

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  async function askAi(text: string) {
    if (text === "Compare two tenders") {
      router.push(`/${locale}/tenders/compare`);
      return;
    }
    const trimmed = text.trim();
    if (!trimmed) return;
    setQuestion(trimmed);
    setAsking(true);
    setRagError("");
    try {
      const res = await apiClient.queryRag({
        tender_id: active?.id ?? null,
        question: trimmed,
        include_org_profile: true,
        max_citations: 3,
      });
      setRagRes(res);
    } catch (err) {
      setRagError(err instanceof Error ? err.message : "Could not get an answer right now.");
    } finally {
      setAsking(false);
    }
  }

  function handleAskSubmit(e: FormEvent) {
    e.preventDefault();
    void askAi(question);
  }

  let cumulativeOffset = 0;

  return (
    <div className="ti-ref-dash-shell">
      {/* Main Left Workspace */}
      <div style={{ display: "grid", gap: 14, minWidth: 0 }}>
        {/* Hero Banner with Blue Architectural Background Image */}
        <section
          style={{
            position: "relative",
            borderRadius: 18,
            overflow: "hidden",
            border: "1px solid #bfdbfe",
            backgroundColor: "#eff6ff",
            backgroundImage:
              "linear-gradient(92deg, rgba(248,250,252,0.96) 0%, rgba(239,246,255,0.92) 48%, rgba(219,234,254,0.35) 100%), url('/images/dashboard-hero-blue.jpg')",
            backgroundSize: "cover",
            backgroundPosition: "center right",
            padding: "24px 26px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 18,
            flexWrap: "wrap",
            minHeight: 168,
          }}
        >
          <div style={{ maxWidth: 480, position: "relative", zIndex: 2 }}>
            <div style={{ fontSize: 13.5, fontWeight: 700, color: "#0f172a" }}>
              {greeting}, {firstName}
            </div>
            <div style={{ fontSize: 12, color: "#475569", marginBottom: 10 }}>
              Your procurement intelligence at one place
            </div>
            <h1
              style={{
                margin: 0,
                fontSize: "clamp(1.55rem, 2.5vw, 2.05rem)",
                lineHeight: 1.12,
                letterSpacing: "-0.025em",
                color: "#0f172a",
              }}
            >
              Win smarter tenders with
              <br />
              <span style={{ color: "#2563eb" }}>AI-powered insights</span>
            </h1>
            <div style={{ display: "flex", gap: 10, marginTop: 16, flexWrap: "wrap" }}>
              <Button
                variant="primary"
                size="sm"
                rightIcon={<ArrowRight size={14} />}
                onClick={() => onNavigate("tenders")}
              >
                Explore Opportunities
              </Button>
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Scale size={14} />}
                onClick={() => router.push(`/${locale}/tenders/compare`)}
              >
                Compare Tenders
              </Button>
            </div>
          </div>

          {/* Live Floating Metric Chips over Hero Art */}
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", position: "relative", zIndex: 2 }}>
            <div
              style={{
                background: "rgba(255,255,255,0.92)",
                backdropFilter: "blur(8px)",
                border: "1px solid #bfdbfe",
                borderRadius: 14,
                padding: "12px 16px",
                boxShadow: "0 10px 26px rgba(15, 23, 42, 0.08)",
                minWidth: 148,
              }}
            >
              <div style={{ fontSize: 11, fontWeight: 600, color: "#64748b" }}>Pipeline Value</div>
              <strong style={{ fontSize: 19, color: "#0f172a", fontVariantNumeric: "tabular-nums" }}>
                {pipelineValueInr > 0 ? formatInrCompact(pipelineValueInr) : "—"}
              </strong>
              <div style={{ fontSize: 11, fontWeight: 700, color: "#2563eb", marginTop: 2 }}>
                {openTenders.length} open bids
              </div>
            </div>

            <div
              style={{
                background: "#0f172a",
                border: "1px solid rgba(96,165,250,0.35)",
                borderRadius: 14,
                padding: "12px 16px",
                color: "#ffffff",
                boxShadow: "0 10px 26px rgba(15, 23, 42, 0.16)",
                minWidth: 132,
              }}
            >
              <div style={{ fontSize: 11, fontWeight: 600, color: "#93c5fd" }}>Avg Match</div>
              <strong style={{ fontSize: 19, fontVariantNumeric: "tabular-nums" }}>
                {avgMatchScore}%
              </strong>
              <div style={{ fontSize: 11, color: "#cbd5e1", marginTop: 2 }}>
                Profile fit
              </div>
            </div>
          </div>
        </section>

        {/* 6-Card Compact KPI Strip */}
        <div className="ti-ref-kpi-6">
          {[
            { label: "Total Opportunities", val: String(totalTenders), sub: "Available tenders", icon: FileText, color: "#2563eb", bg: "#eff6ff" },
            { label: "Pipeline Value", val: pipelineValueInr > 0 ? formatInrCompact(pipelineValueInr) : "—", sub: "Active estimates", icon: TrendingUp, color: "#0f172a", bg: "#f1f5f9" },
            { label: "Avg Match Score", val: `${avgMatchScore}%`, sub: "Company profile fit", icon: Target, color: "#4f46e5", bg: "#eef2ff" },
            { label: "Closing Soon", val: String(closingSoon7), sub: "Within 7 days", icon: Clock, color: "#e11d48", bg: "#fff1f2" },
            { label: "EMD Exempt", val: String(msmeExemptCount), sub: "MSME eligible", icon: ShieldCheck, color: "#059669", bg: "#ecfdf5" },
            { label: "Bid Ready", val: `${bidPacket?.completeness_score ?? vaultStats.score}%`, sub: bidPacket ? "Current draft" : "Vault readiness", icon: FileCheck2, color: "#d97706", bg: "#fffbeb" },
          ].map(({ label, val, sub, icon: Icon, color, bg }) => (
            <button
              key={label}
              type="button"
              onClick={() => onNavigate("tenders")}
              className="ti-kpi-clean"
              style={{ padding: "14px 14px", gap: 6 }}
            >
              <span
                style={{
                  width: 30,
                  height: 30,
                  borderRadius: 8,
                  background: bg,
                  color,
                  display: "grid",
                  placeItems: "center",
                }}
              >
                <Icon size={15} />
              </span>
              <strong style={{ fontSize: 19, color: "#0f172a", fontVariantNumeric: "tabular-nums", letterSpacing: "-0.02em" }}>
                {val}
              </strong>
              <span style={{ fontSize: 11.5, fontWeight: 700, color: "#334155", lineHeight: 1.25 }}>
                {label}
              </span>
              <span style={{ fontSize: 10.5, color: "#64748b" }}>{sub}</span>
            </button>
          ))}
        </div>

        {/* 3-Card Analytics Row */}
        <div className="ti-ref-analytics-3">
          {/* Card 1: Monthly Bar Chart */}
          <section className="card" style={{ padding: 16, borderColor: "#e2e8f0", borderRadius: 14, display: "grid", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 13.5, color: "#0f172a", display: "inline-flex", alignItems: "center", gap: 6 }}>
                <BarChart3 size={15} color="#2563eb" /> Tender Analytics
              </strong>
              <span className="pill pill-slate">Recent</span>
            </div>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 14, height: 124, paddingTop: 8 }}>
              {monthlyBars.map((b, i) => {
                const metric = b.value > 0 ? b.value : b.count;
                const h = Math.max(18, Math.round((metric / maxBarVal) * 100));
                const activeBar = i === monthlyBars.length - 1;
                return (
                  <div
                    key={b.label}
                    style={{
                      flex: 1,
                      height: "100%",
                      display: "flex",
                      flexDirection: "column",
                      alignItems: "center",
                      justifyContent: "flex-end",
                      gap: 6,
                      minWidth: 0,
                    }}
                  >
                    <div
                      title={`${b.label}: ${b.count} tender(s)${b.value > 0 ? ` · ${formatInrCompact(b.value)}` : ""}`}
                      style={{
                        width: "100%",
                        maxWidth: 34,
                        height: `${h}%`,
                        minHeight: 16,
                        borderRadius: "6px 6px 3px 3px",
                        background: activeBar ? "#0f172a" : "#3b82f6",
                        opacity: activeBar ? 1 : 0.85,
                      }}
                    />
                    <span style={{ fontSize: 11, color: "#64748b", fontWeight: 600 }}>{b.label}</span>
                  </div>
                );
              })}
              {monthlyBars.length === 0 && (
                <div style={{ fontSize: 12.5, color: "#64748b", alignSelf: "center", width: "100%", textAlign: "center" }}>
                  Add tenders to view trends
                </div>
              )}
            </div>
          </section>

          {/* Card 2: SVG Donut Status Distribution */}
          <section className="card" style={{ padding: 16, borderColor: "#e2e8f0", borderRadius: 14, display: "grid", gap: 12 }}>
            <strong style={{ fontSize: 13.5, color: "#0f172a" }}>Tender Status Distribution</strong>
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <div style={{ position: "relative", width: 104, height: 104, flexShrink: 0 }}>
                <svg viewBox="0 0 100 100" style={{ width: "100%", height: "100%", transform: "rotate(-90deg)" }}>
                  <circle cx="50" cy="50" r={donutRadius} fill="none" stroke="#f1f5f9" strokeWidth="14" />
                  {statusSlices.map((slice) => {
                    const segLen = (slice.count / donutTotal) * donutCircumference;
                    const offset = cumulativeOffset;
                    cumulativeOffset += segLen;
                    if (slice.count === 0) return null;
                    return (
                      <circle
                        key={slice.label}
                        cx="50"
                        cy="50"
                        r={donutRadius}
                        fill="none"
                        stroke={slice.color}
                        strokeWidth="14"
                        strokeDasharray={`${segLen} ${donutCircumference - segLen}`}
                        strokeDashoffset={-offset}
                      />
                    );
                  })}
                </svg>
                <div
                  style={{
                    position: "absolute",
                    inset: 0,
                    display: "grid",
                    placeContent: "center",
                    textAlign: "center",
                  }}
                >
                  <strong style={{ fontSize: 18, lineHeight: 1, color: "#0f172a" }}>{totalTenders}</strong>
                  <span style={{ fontSize: 10, color: "#64748b", marginTop: 2 }}>Total</span>
                </div>
              </div>
              <div style={{ display: "grid", gap: 7, flex: 1 }}>
                {statusSlices.map((slice) => (
                  <div key={slice.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12 }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "#334155", fontWeight: 500 }}>
                      <span style={{ width: 8, height: 8, borderRadius: 999, background: slice.color }} />
                      {slice.label}
                    </span>
                    <strong style={{ color: "#0f172a", fontVariantNumeric: "tabular-nums" }}>{slice.pct}%</strong>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* Card 3: Top Sectors */}
          <section className="card" style={{ padding: 16, borderColor: "#e2e8f0", borderRadius: 14, display: "grid", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 13.5, color: "#0f172a" }}>Top Sectors</strong>
              <button
                type="button"
                onClick={() => onNavigate("tenders")}
                style={{ border: 0, background: "none", color: "#2563eb", fontSize: 11.5, fontWeight: 600 }}
              >
                View All →
              </button>
            </div>
            <div style={{ display: "grid", gap: 9 }}>
              {topSectors.map((sec) => (
                <div key={sec.label} style={{ display: "grid", gap: 4 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                    <span style={{ color: "#334155", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {sec.label}
                    </span>
                    <strong style={{ color: "#0f172a", fontVariantNumeric: "tabular-nums" }}>{sec.pct}%</strong>
                  </div>
                  <div style={{ height: 6, borderRadius: 999, background: "#f1f5f9", overflow: "hidden" }}>
                    <div style={{ width: `${Math.max(6, sec.pct)}%`, height: "100%", borderRadius: 999, background: "#2563eb" }} />
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* Priority Matched Tenders Table with Filter Pills */}
        <section className="card" style={{ borderColor: "#e2e8f0", borderRadius: 14, padding: 0, overflow: "hidden" }}>
          <div
            style={{
              padding: "14px 18px",
              borderBottom: "1px solid #e2e8f0",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              flexWrap: "wrap",
            }}
          >
            <div>
              <strong style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 14.5, color: "#0f172a" }}>
                <Star size={15} color="#d97706" fill="#fbbf24" /> Priority Matched Tenders
              </strong>
              <div style={{ fontSize: 11.5, color: "#64748b", marginTop: 2 }}>
                Best opportunities for {org?.name ?? "your company"}
              </div>
            </div>

            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {([
                ["all", "All"],
                ["best", "Best Matches"],
                ["closing", "Closing Soon"],
                ["high", "High Value"],
                ["msme", "EMD Exempt"],
              ] as Array<[TableFilter, string]>).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setTableFilter(id)}
                  style={{
                    border: tableFilter === id ? "1px solid #0f172a" : "1px solid #e2e8f0",
                    background: tableFilter === id ? "#0f172a" : "#ffffff",
                    color: tableFilter === id ? "#ffffff" : "#475569",
                    borderRadius: 999,
                    padding: "4px 11px",
                    fontSize: 11.5,
                    fontWeight: 600,
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
                  <th style={{ textAlign: "left", padding: "9px 14px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Tender Title</th>
                  <th style={{ textAlign: "left", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Authority</th>
                  <th style={{ textAlign: "left", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Sector</th>
                  <th style={{ textAlign: "right", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Value</th>
                  <th style={{ textAlign: "center", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Match</th>
                  <th style={{ textAlign: "left", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Eligibility</th>
                  <th style={{ textAlign: "left", padding: "9px 8px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Deadline</th>
                  <th style={{ textAlign: "right", padding: "9px 14px", fontSize: 11, fontWeight: 700, color: "#64748b" }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredTableRows.map((t) => {
                  const score = scoreMap.get(t.id);
                  return (
                    <tr key={t.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                      <td style={{ padding: "11px 14px", fontWeight: 600, fontSize: 12.5, color: "#0f172a", maxWidth: 220 }}>
                        {t.title}
                      </td>
                      <td style={{ padding: "11px 8px", fontSize: 11.5, color: "#475569", whiteSpace: "nowrap" }}>
                        {t.portal_slug.toUpperCase()}
                      </td>
                      <td style={{ padding: "11px 8px", fontSize: 11.5, color: "#475569", whiteSpace: "nowrap" }}>
                        {formatCategoryLabel(t.category)}
                      </td>
                      <td style={{ padding: "11px 8px", textAlign: "right", fontWeight: 700, fontSize: 12, color: "#0f172a", whiteSpace: "nowrap" }}>
                        {t.estimated_value_inr != null ? formatInrCompact(t.estimated_value_inr) : "—"}
                      </td>
                      <td style={{ padding: "11px 8px", textAlign: "center" }}>
                        <span className="pill pill-blue">{score != null ? `${score}%` : "—"}</span>
                      </td>
                      <td style={{ padding: "11px 8px", whiteSpace: "nowrap", fontSize: 11.5, fontWeight: 600 }}>
                        {t.is_msme_exempt ? (
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "#059669" }}>
                            <CheckCircle2 size={13} /> Eligible
                          </span>
                        ) : (
                          <span style={{ color: "#d97706" }}>Review</span>
                        )}
                      </td>
                      <td style={{ padding: "11px 8px", whiteSpace: "nowrap", fontSize: 11.5, color: "#be123c", fontWeight: 600 }}>
                        {formatShortDate(t.deadline_at)}
                      </td>
                      <td style={{ padding: "11px 14px", textAlign: "right", whiteSpace: "nowrap" }}>
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={() => {
                            onSelectTender(t);
                            onOpenTenderDetail(t);
                          }}
                        >
                          Analyze →
                        </Button>
                      </td>
                    </tr>
                  );
                })}
                {filteredTableRows.length === 0 && (
                  <tr>
                    <td colSpan={8} style={{ padding: 22, textAlign: "center", fontSize: 13, color: "#64748b" }}>
                      No tenders match this filter right now.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Right Dedicated Rail: Ask AI Assistant + Upcoming Deadlines + Functional Shortcut */}
      <aside style={{ display: "grid", gap: 14, minWidth: 0, width: "100%", overflow: "hidden" }}>
        <section
          className="card"
          style={{
            borderColor: "#e2e8f0",
            borderRadius: 16,
            padding: 15,
            display: "grid",
            gap: 11,
            minWidth: 0,
            overflow: "hidden",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13.5, color: "#0f172a" }}>
              <Sparkles size={15} color="#4f46e5" /> Ask AI Assistant
            </strong>
            <button
              type="button"
              onClick={() => onNavigate("ask-ai")}
              style={{ border: 0, background: "none", color: "#2563eb", fontSize: 12, fontWeight: 700 }}
            >
              Open →
            </button>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "10px 12px",
              borderRadius: 12,
              background: "#eff6ff",
              border: "1px solid #dbeafe",
            }}
          >
            <span
              style={{
                width: 34,
                height: 34,
                borderRadius: 999,
                background: "#2563eb",
                color: "#ffffff",
                display: "grid",
                placeItems: "center",
                flexShrink: 0,
              }}
            >
              <Bot size={18} />
            </span>
            <div style={{ fontSize: 12.5, lineHeight: 1.35, color: "#0f172a" }}>
              <strong>Hello {firstName}!</strong>
              <div style={{ color: "#475569" }}>How can I help you today?</div>
            </div>
          </div>

          <div style={{ display: "grid", gap: 6 }}>
            {AI_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void askAi(prompt)}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "8px 11px",
                  borderRadius: 10,
                  border: "1px solid #e2e8f0",
                  background: "#f8fafc",
                  color: "#334155",
                  fontSize: 12,
                  fontWeight: 600,
                  textAlign: "left",
                }}
              >
                <span>{prompt}</span>
                <ChevronRight size={14} color="#2563eb" />
              </button>
            ))}
          </div>

          <form onSubmit={handleAskSubmit} style={{ display: "flex", gap: 6 }}>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask anything..."
              style={{
                flex: 1,
                minWidth: 0,
                border: "1px solid #cbd5e1",
                borderRadius: 9,
                padding: "8px 10px",
                fontSize: 12.5,
                outline: "none",
              }}
            />
            <Button variant="primary" size="sm" loading={asking} type="submit" aria-label="Send question">
              <Send size={13} />
            </Button>
          </form>

          {asking && <StatusItem status="loading" label="Finding answer..." meta={`${elapsed.toFixed(1)}s`} />}
          {ragError && <StatusItem status="error" label={ragError} />}
          {!asking && ragRes && (
            <div
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                background: "#f8fafc",
                border: "1px solid #e2e8f0",
                fontSize: 12,
                lineHeight: 1.5,
                color: "#334155",
              }}
            >
              {ragRes.answer.slice(0, 210)}
              {ragRes.answer.length > 210 ? "…" : ""}
            </div>
          )}
        </section>

        {/* Upcoming Deadlines */}
        <section className="card" style={{ borderColor: "#e2e8f0", borderRadius: 16, padding: 15, display: "grid", gap: 10, minWidth: 0, overflow: "hidden" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13.5, color: "#0f172a" }}>
              <CalendarClock size={15} color="#e11d48" /> Upcoming Deadlines
            </strong>
            <button
              type="button"
              onClick={() => onNavigate("tenders")}
              style={{ border: 0, background: "none", color: "#2563eb", fontSize: 11.5, fontWeight: 600 }}
            >
              View All →
            </button>
          </div>
          <div style={{ display: "grid", gap: 8, minWidth: 0 }}>
            {closingSoonList.slice(0, 4).map((t) => {
              const d = daysUntil(t.deadline_at);
              const urgent = d !== null && d <= 3;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    onSelectTender(t);
                    onOpenTenderDetail(t);
                  }}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    padding: "9px 10px",
                    borderRadius: 10,
                    border: "1px solid #f1f5f9",
                    background: "#f8fafc",
                    textAlign: "left",
                    width: "100%",
                    minWidth: 0,
                    overflow: "hidden",
                  }}
                >
                  <div style={{ minWidth: 0, flex: 1, overflow: "hidden" }}>
                    <div style={{ fontSize: 12.5, fontWeight: 600, color: "#0f172a", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {t.title}
                    </div>
                    <div style={{ fontSize: 11, color: "#64748b", marginTop: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {t.portal_slug.toUpperCase()}
                      {t.estimated_value_inr != null ? ` · ${formatInrCompact(t.estimated_value_inr)}` : ""}
                    </div>
                  </div>
                  <span
                    style={{
                      fontSize: 10.5,
                      fontWeight: 700,
                      padding: "3px 8px",
                      borderRadius: 999,
                      whiteSpace: "nowrap",
                      flexShrink: 0,
                      background: urgent ? "#fff1f2" : "#fffbeb",
                      color: urgent ? "#be123c" : "#b45309",
                    }}
                  >
                    {d !== null && d >= 0 ? `${d}d left` : formatShortDate(t.deadline_at)}
                  </span>
                </button>
              );
            })}
            {closingSoonList.length === 0 && (
              <span style={{ fontSize: 12.5, color: "#64748b" }}>No upcoming deadlines listed yet.</span>
            )}
          </div>
        </section>

        {/* Functional Dark Navy Compare Shortcut (replaces fake promo card) */}
        <button
          type="button"
          onClick={() => router.push(`/${locale}/tenders/compare`)}
          style={{
            border: 0,
            borderRadius: 16,
            padding: "18px 18px",
            background: "linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%)",
            color: "#ffffff",
            textAlign: "left",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            boxShadow: "0 12px 28px rgba(15, 23, 42, 0.16)",
          }}
        >
          <div>
            <strong style={{ display: "block", fontSize: 14.5 }}>Compare Two Tenders</strong>
            <span style={{ fontSize: 12, color: "#bfdbfe" }}>
              Side-by-side EMD, value &amp; deadline check
            </span>
          </div>
          <span
            style={{
              width: 34,
              height: 34,
              borderRadius: 999,
              background: "rgba(255,255,255,0.16)",
              display: "grid",
              placeItems: "center",
              flexShrink: 0,
            }}
          >
            <ArrowRight size={16} />
          </span>
        </button>
      </aside>
    </div>
  );
}
