"use client";

import dynamic from "next/dynamic";
import { FormEvent, useMemo, useState } from "react";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  FileCheck2,
  FileText,
  FileUp,
  Search,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { AiButton, Button, TenderTicker } from "@/components/ui";
import { apiClient } from "@/lib/api/tenders/api-client";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "@/lib/services/tenders/formatters";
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

const PixiHero3D = dynamic(
  () => import("@/components/modules/tenders/shared/PixiHero3D").then((m) => m.PixiHero3D),
  { ssr: false },
);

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

function categoryAccent(slug: string): string {
  if (slug.includes("electrical")) return "#f59e0b";
  if (slug.includes("civil")) return "#0284c7";
  if (slug.includes("it-")) return "#6366f1";
  if (slug.includes("housekeeping")) return "#10b981";
  return "#0a6e62";
}

export function DashboardView({
  userName = "there",
  org,
  summary,
  tenders,
  suggestions,
  selectedTender,
  eligibility,
  bidPacket,
  onSelectTender,
  onOpenTenderDetail,
  onNavigate,
}: Props) {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [ragRes, setRagRes] = useState<RagQueryResponse | null>(null);
  const [ragError, setRagError] = useState("");

  const active = selectedTender ?? suggestions[0]?.tender ?? tenders[0] ?? null;
  const firstName = userName.trim().split(/\s+/)[0] || "there";
  const vaultStats = computeVaultCompleteness(org);
  const totalTenders = summary?.total_tenders ?? tenders.length;

  const otherRecommended = useMemo(() => {
    const baseList = suggestions.length
      ? suggestions.map((s) => ({ tender: s.tender, reason: s.reason }))
      : tenders.map((t) => ({ tender: t, reason: formatCategoryLabel(t.category) }));
    return baseList.filter((item) => item.tender.id !== active?.id).slice(0, 4);
  }, [suggestions, tenders, active?.id]);

  const closingSoon = useMemo(() => {
    return tenders
      .filter((t) => t.status === "open" && t.deadline_at)
      .sort((a, b) => new Date(a.deadline_at!).getTime() - new Date(b.deadline_at!).getTime())
      .slice(0, 4);
  }, [tenders]);

  async function handleAskQuick(e: FormEvent) {
    e.preventDefault();
    if (!question.trim() || !active) return;
    setAsking(true);
    setRagError("");
    try {
      const res = await apiClient.queryRag({
        tender_id: active.id,
        question: question.trim(),
        max_citations: 3,
      });
      setRagRes(res);
    } catch (err) {
      setRagError(err instanceof Error ? err.message : "Failed to query evidence");
    } finally {
      setAsking(false);
    }
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Hero Welcome Banner with framed PixiJS 3D sculpture */}
      <div
        className="hero-banner"
        style={{
          position: "relative",
          overflow: "hidden",
          background: "linear-gradient(125deg, #08242b 0%, #0b514c 52%, #0d7a6c 100%)",
          padding: "24px 28px",
          minHeight: 112,
        }}
      >
        <PixiHero3D variant="banner" />
        <div
          style={{
            position: "relative",
            zIndex: 2,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 16,
            flexWrap: "wrap",
            width: "100%",
          }}
        >
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: 24, color: "#ffffff", letterSpacing: "-0.02em" }}>
              Welcome, {firstName}
            </h2>
            <p style={{ margin: 0, fontSize: 13.5, color: "#d1ede7" }}>
              Track live tenders, check eligibility, and ask AI across every department.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Button
              variant="secondary"
              size="md"
              leftIcon={<Search size={15} color="#08695c" />}
              onClick={() => onNavigate("tenders")}
            >
              Browse Tenders
            </Button>
            <Button
              variant="accent"
              size="md"
              leftIcon={<FileUp size={15} />}
              onClick={() => onNavigate("upload")}
            >
              Upload PDF
            </Button>
          </div>
        </div>
      </div>

      {/* Live Open Tenders Market Ticker */}
      <TenderTicker tenders={tenders} onSelect={(t) => onSelectTender(t)} />

      {/* Setup Checklist Rail */}
      <div className="setup-checklist">
        <strong style={{ fontSize: 13, color: "#08242b", marginRight: 4 }}>Setup Checklist</strong>
        <button type="button" className="setup-step" onClick={() => onNavigate("settings")}>
          <span>1. Company Vault</span>
          <span className={`pill ${vaultStats.isComplete ? "pill-emerald" : "pill-amber"}`}>
            {vaultStats.isComplete ? "Done" : `${vaultStats.score}%`}
          </span>
        </button>
        <span style={{ color: "#cbd5e1" }}>·</span>
        <button type="button" className="setup-step" onClick={() => onNavigate("tenders")}>
          <span>2. Tenders Tracked</span>
          <span className={`pill ${totalTenders > 0 ? "pill-emerald" : "pill-slate"}`}>
            {totalTenders > 0 ? `Done (${totalTenders})` : "Pending"}
          </span>
        </button>
        <span style={{ color: "#cbd5e1" }}>·</span>
        <button type="button" className="setup-step" onClick={() => onNavigate("ask-ai")}>
          <span>3. Ask AI</span>
        </button>
        <span style={{ color: "#cbd5e1" }}>·</span>
        <button
          type="button"
          className="setup-step"
          onClick={() =>
            active ? onOpenTenderDetail(active, "requirements") : onNavigate("bid-builder")
          }
        >
          <span>4. Bid Packet</span>
          {bidPacket && <span className="pill pill-emerald">{bidPacket.completeness_score}%</span>}
        </button>
      </div>

      {/* Color-Coded KPI Row */}
      <div className="kpi-grid">
        <button
          type="button"
          className="kpi-card"
          style={{
            textAlign: "left",
            cursor: "pointer",
            width: "100%",
            borderTop: "3px solid #0a6e62",
            background: "linear-gradient(180deg, #f2faf8 0%, #ffffff 48%)",
          }}
          onClick={() => onNavigate("tenders")}
        >
          <div className="kpi-icon" style={{ background: "#0a6e62", color: "#ffffff", boxShadow: "0 4px 10px rgba(10,110,98,0.28)" }}>
            <FileText size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#4b6369", fontWeight: 600 }}>Total Tenders</div>
            <strong style={{ fontSize: 25, color: "#0a6e62" }}>{totalTenders}</strong>
          </div>
        </button>

        <button
          type="button"
          className="kpi-card"
          style={{
            textAlign: "left",
            cursor: "pointer",
            width: "100%",
            borderTop: "3px solid #e11d48",
            background: "linear-gradient(180deg, #fff1f2 0%, #ffffff 48%)",
          }}
          onClick={() => onNavigate("tenders")}
        >
          <div className="kpi-icon" style={{ background: "#e11d48", color: "#ffffff", boxShadow: "0 4px 10px rgba(225,29,72,0.28)" }}>
            <CalendarClock size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#881337", fontWeight: 600 }}>Closing in 7 Days</div>
            <strong style={{ fontSize: 25, color: "#be123c" }}>{summary?.closing_within_7_days ?? 0}</strong>
          </div>
        </button>

        <button
          type="button"
          className="kpi-card"
          style={{
            textAlign: "left",
            cursor: "pointer",
            width: "100%",
            borderTop: "3px solid #059669",
            background: "linear-gradient(180deg, #ecfdf5 0%, #ffffff 48%)",
          }}
          onClick={() => onNavigate("tenders")}
        >
          <div className="kpi-icon" style={{ background: "#059669", color: "#ffffff", boxShadow: "0 4px 10px rgba(5,150,105,0.28)" }}>
            <CheckCircle2 size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#065f46", fontWeight: 600 }}>MSME EMD Exempt</div>
            <strong style={{ fontSize: 25, color: "#047857" }}>{summary?.msme_exempt_count ?? 0}</strong>
          </div>
        </button>

        <button
          type="button"
          className="kpi-card"
          style={{
            textAlign: "left",
            cursor: "pointer",
            width: "100%",
            borderTop: "3px solid #d97706",
            background: "linear-gradient(180deg, #fffbeb 0%, #ffffff 48%)",
          }}
          onClick={() => onNavigate("settings")}
        >
          <div className="kpi-icon" style={{ background: "#d97706", color: "#ffffff", boxShadow: "0 4px 10px rgba(217,119,6,0.28)" }}>
            <FileCheck2 size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#92400e", fontWeight: 600 }}>Vault Match Score</div>
            <strong style={{ fontSize: 25, color: "#b45309" }}>
              {eligibility ? `${eligibility.overall_score}%` : `${vaultStats.score}%`}
            </strong>
          </div>
        </button>
      </div>

      {/* Main 2-Column Workspace */}
      <div className="split-dashboard" style={{ alignItems: "start" }}>
        <div style={{ display: "grid", gap: 16 }}>
          {active ? (
            <div
              className="card"
              style={{
                display: "grid",
                gap: 16,
                borderLeft: `5px solid ${categoryAccent(active.category)}`,
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  gap: 12,
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: "flex", gap: 8, marginBottom: 8, flexWrap: "wrap" }}>
                    <span className="pill pill-blue">{formatCategoryLabel(active.category)}</span>
                    <span className={`pill ${active.status === "open" ? "pill-emerald" : "pill-slate"}`}>
                      {active.status.toUpperCase()}
                    </span>
                    {active.is_msme_exempt && (
                      <span className="pill pill-amber">MSME Exempt</span>
                    )}
                  </div>
                  <h2 style={{ margin: "0 0 4px", fontSize: 19, color: "#08242b", lineHeight: 1.3 }}>
                    {active.title}
                  </h2>
                  <div style={{ fontSize: 12.5, color: "#5c7076" }}>
                    {active.issuing_authority || active.portal_slug} ·{" "}
                    <span className="mono">{active.reference_number}</span>
                  </div>
                </div>
                <span
                  className={`pill ${eligibility?.eligible ? "pill-emerald" : "pill-amber"}`}
                  style={{ flexShrink: 0 }}
                >
                  {eligibility?.eligible ? "Eligible" : "Needs Review"}
                </span>
              </div>

              {/* Colored Micro-Stat Tiles */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(125px, 1fr))",
                  gap: 10,
                }}
              >
                <div style={{ padding: "10px 12px", borderRadius: 10, background: "#f0f9ff", border: "1px solid #bae6fd" }}>
                  <div style={{ fontSize: 11, color: "#0369a1", fontWeight: 600 }}>Estimated Cost</div>
                  <strong style={{ fontSize: 15, color: "#0c4a6e" }}>
                    {formatInrCompact(active.estimated_value_inr)}
                  </strong>
                </div>
                <div style={{ padding: "10px 12px", borderRadius: 10, background: "#fffbeb", border: "1px solid #fde68a" }}>
                  <div style={{ fontSize: 11, color: "#92400e", fontWeight: 600 }}>EMD Amount</div>
                  <strong style={{ fontSize: 15, color: "#78350f" }}>
                    {active.is_msme_exempt && org?.is_msme_registered
                      ? "₹0 (Waived)"
                      : formatInrCompact(active.emd_amount_inr)}
                  </strong>
                </div>
                <div style={{ padding: "10px 12px", borderRadius: 10, background: "#fff1f2", border: "1px solid #fecdd3" }}>
                  <div style={{ fontSize: 11, color: "#9f1239", fontWeight: 600 }}>Deadline</div>
                  <strong style={{ fontSize: 14.5, color: "#881337" }}>
                    {formatShortDate(active.deadline_at)}
                  </strong>
                </div>
                <div style={{ padding: "10px 12px", borderRadius: 10, background: "#ecfdf5", border: "1px solid #a7f3d0" }}>
                  <div style={{ fontSize: 11, color: "#065f46", fontWeight: 600 }}>Portal / State</div>
                  <strong style={{ fontSize: 13.5, color: "#064e3b" }}>
                    {active.portal_slug} · {active.location_state || "India"}
                  </strong>
                </div>
              </div>

              {/* Match Progress */}
              <div>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: 12,
                    color: "#4b6369",
                    marginBottom: 5,
                  }}
                >
                  <span>Compatibility with {org?.name ?? "your Company Vault"}</span>
                  <strong style={{ color: "#08695c" }}>{eligibility?.overall_score ?? 0}% Match</strong>
                </div>
                <div style={{ height: 9, borderRadius: 999, background: "#e7efed", overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${eligibility?.overall_score ?? 0}%`,
                      height: "100%",
                      background: "linear-gradient(90deg, #0a6e62, #10b981, #f59e0b)",
                      borderRadius: 999,
                    }}
                  />
                </div>
              </div>

              {/* Primary Actions */}
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <Button
                  variant="primary"
                  size="sm"
                  rightIcon={<ArrowRight size={14} />}
                  onClick={() => onOpenTenderDetail(active, "overview")}
                >
                  Open Workspace
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<Upload size={14} color="#08695c" />}
                  onClick={() => onOpenTenderDetail(active, "documents")}
                >
                  Upload RFP
                </Button>
                <AiButton size="sm" onClick={() => onNavigate("ask-ai")}>
                  Full Ask AI
                </AiButton>
              </div>

              {/* Quick Ask Divider */}
              <form
                onSubmit={handleAskQuick}
                style={{
                  display: "flex",
                  gap: 10,
                  alignItems: "center",
                  paddingTop: 14,
                  borderTop: "1px solid #e6efed",
                }}
              >
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Quick question about this tender (turnover, EMD, deadline)..."
                  style={{
                    flex: 1,
                    border: "1px solid #cde0dc",
                    background: "#f8fbfa",
                    borderRadius: 999,
                    padding: "10px 16px",
                    fontSize: 13.5,
                  }}
                />
                <AiButton type="submit" size="md" loading={asking}>
                  {asking ? "Thinking" : "Ask AI"}
                </AiButton>
              </form>

              {(ragRes || ragError) && (
                <div>
                  {ragError && <div className="notice-banner notice-error">{ragError}</div>}
                  {ragRes && (
                    <div
                      style={{
                        background: ragRes.status === "answered" ? "#eef6f4" : "#fffbeb",
                        border: `1px solid ${ragRes.status === "answered" ? "#bddad3" : "#fde68a"}`,
                        borderRadius: 10,
                        padding: 12,
                        fontSize: 13.5,
                        lineHeight: 1.55,
                      }}
                    >
                      {ragRes.answer}
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>No tenders in your workspace yet</h3>
              <p style={{ color: "#5c7076", fontSize: 14 }}>
                Upload a tender PDF or import your tender JSON list in Browse Tenders to see live
                eligibility scores and AI answers.
              </p>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <button className="btn btn-primary" type="button" onClick={() => onNavigate("upload")}>
                  <FileUp size={15} /> Upload Tender PDF
                </button>
                <button className="btn btn-secondary" type="button" onClick={() => onNavigate("tenders")}>
                  <Search size={15} /> Browse Tenders
                </button>
              </div>
            </div>
          )}

          {/* More Recommended Tenders with category left stripes */}
          {otherRecommended.length > 0 && (
            <div className="card">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 12,
                }}
              >
                <strong style={{ fontSize: 15, color: "#08242b" }}>
                  More Recommended Tenders
                </strong>
                <button
                  className="btn btn-secondary"
                  type="button"
                  style={{ padding: "5px 10px", fontSize: 12 }}
                  onClick={() => onNavigate("tenders")}
                >
                  Browse All →
                </button>
              </div>
              <div style={{ display: "grid", gap: 9 }}>
                {otherRecommended.map(({ tender, reason }) => (
                  <button
                    key={tender.id}
                    type="button"
                    onClick={() => onSelectTender(tender)}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                      padding: "11px 14px",
                      borderRadius: 10,
                      border: "1px solid #dce7e5",
                      borderLeft: `4px solid ${categoryAccent(tender.category)}`,
                      background: "#ffffff",
                      textAlign: "left",
                      width: "100%",
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 13.5, color: "#08242b" }}>
                        {tender.title}
                      </div>
                      <div style={{ fontSize: 12, color: "#5c7076", marginTop: 2 }}>{reason}</div>
                    </div>
                    <span className="pill pill-slate" style={{ flexShrink: 0 }}>
                      {formatShortDate(tender.deadline_at)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Rail: Vibrant Quick Actions + Urgency Closing Soon */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card">
            <strong style={{ display: "block", fontSize: 15, marginBottom: 12, color: "#08242b" }}>
              Quick Actions
            </strong>
            <div className="quick-action-grid">
              <button
                type="button"
                className="quick-action-tile"
                style={{ background: "#f0fdfa", borderColor: "#99f6e4" }}
                onClick={() => onNavigate("upload")}
              >
                <div style={{ width: 40, height: 40, borderRadius: 11, background: "#0a6e62", color: "#fff", display: "grid", placeItems: "center" }}>
                  <FileUp size={19} />
                </div>
                <span>Upload PDF</span>
                <span style={{ fontSize: 11, fontWeight: 500, color: "#4b6369" }}>Auto-analyze NIT</span>
              </button>
              <button
                type="button"
                className="quick-action-tile"
                style={{ background: "#eff6ff", borderColor: "#bfdbfe" }}
                onClick={() => onNavigate("ask-ai")}
              >
                <div style={{ width: 40, height: 40, borderRadius: 11, background: "#2563eb", color: "#fff", display: "grid", placeItems: "center" }}>
                  <Sparkles size={19} />
                </div>
                <span>Ask AI</span>
                <span style={{ fontSize: 11, fontWeight: 500, color: "#4b6369" }}>All departments</span>
              </button>
              <button
                type="button"
                className="quick-action-tile"
                style={{ background: "#ecfdf5", borderColor: "#a7f3d0" }}
                onClick={() => onNavigate("tenders")}
              >
                <div style={{ width: 40, height: 40, borderRadius: 11, background: "#059669", color: "#fff", display: "grid", placeItems: "center" }}>
                  <Search size={19} />
                </div>
                <span>Browse Tenders</span>
                <span style={{ fontSize: 11, fontWeight: 500, color: "#4b6369" }}>Filter &amp; import</span>
              </button>
              <button
                type="button"
                className="quick-action-tile"
                style={{ background: "#fffbeb", borderColor: "#fde68a" }}
                onClick={() => onNavigate("settings")}
              >
                <div style={{ width: 40, height: 40, borderRadius: 11, background: "#d97706", color: "#fff", display: "grid", placeItems: "center" }}>
                  <ShieldCheck size={19} />
                </div>
                <span>Company Vault</span>
                <span style={{ fontSize: 11, fontWeight: 500, color: "#4b6369" }}>GST &amp; turnover</span>
              </button>
            </div>
          </div>

          <div className="card" style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 15, color: "#08242b" }}>Closing Soon</strong>
              <span className="pill pill-red">{closingSoon.length} urgent</span>
            </div>
            {closingSoon.length > 0 ? (
              <div style={{ display: "grid", gap: 8 }}>
                {closingSoon.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => onOpenTenderDetail(t, "overview")}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 10,
                      padding: "10px 12px",
                      borderRadius: 10,
                      border: "1px solid #fee2e2",
                      borderLeft: "4px solid #e11d48",
                      background: "#fffafb",
                      textAlign: "left",
                      width: "100%",
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontSize: 13,
                          fontWeight: 600,
                          color: "#08242b",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {t.title}
                      </div>
                      <div style={{ fontSize: 11.5, color: "#5c7076" }}>
                        {t.portal_slug} · {formatInrCompact(t.estimated_value_inr)}
                      </div>
                    </div>
                    <span className="pill pill-red" style={{ flexShrink: 0, fontSize: 11 }}>
                      {formatShortDate(t.deadline_at)}
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: "#5c7076" }}>
                No upcoming open deadlines right now.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
