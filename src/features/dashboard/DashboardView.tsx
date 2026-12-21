import { FormEvent, useState } from "react";
import {
  AlertTriangle,
  BrainCircuit,
  CalendarClock,
  CheckCircle2,
  FileCheck2,
  FileText,
  FileUp,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiClient } from "../../lib/api-client";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "../../lib/formatters";
import type {
  BidPacket,
  Organization,
  RagQueryResponse,
  Tender,
  TenderEligibility,
  TenderSuggestion,
  TenderSummary,
} from "../../types/api";

interface Props {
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

export function DashboardView({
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
  const missingDocs = (bidPacket?.required_documents ?? []).filter((d) => d.status === "missing");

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
    <>
      <div className="hero-banner">
        <div>
          <h2 style={{ margin: "0 0 4px", fontSize: 20, color: "#ffffff" }}>
            AI-Powered Tender Intelligence
          </h2>
          <p style={{ margin: 0, fontSize: 13, color: "#b5cbd0" }}>
            Get grounded eligibility, checklists &amp; bid packets from any RFP — in seconds.
          </p>
        </div>
        <div className="hero-steps" style={{ gap: 10, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            type="button"
            onClick={() => onNavigate("tenders")}
          >
            <Search size={15} color="#08695c" /> Search Tenders
          </button>
          <button
            className="btn btn-primary"
            type="button"
            style={{ background: "#0a6e62" }}
            onClick={() => onNavigate("upload")}
          >
            <FileUp size={15} /> Upload Tender PDF &amp; Analyze
          </button>
        </div>
      </div>

      {/* KPI Row */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#e6f4f0", color: "#08695c" }}>
            <FileText size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Total Tenders Tracked</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {summary?.total_tenders ?? tenders.length}
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#08242b", color: "#5ec7b2" }}>
            <CalendarClock size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Closing Within 7 Days</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {summary?.closing_within_7_days ?? 0}
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#dcfce7", color: "#166534" }}>
            <CheckCircle2 size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>MSME EMD Exempt</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {summary?.msme_exempt_count ?? 0}
            </strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: "#fef0c7", color: "#8a5300" }}>
            <FileCheck2 size={20} />
          </div>
          <div>
            <div style={{ fontSize: 12, color: "#5c7076" }}>Vault Match Score</div>
            <strong className="mono" style={{ fontSize: 22, color: "#08242b" }}>
              {eligibility ? `${eligibility.overall_score}%` : org?.gst_number ? "Ready" : "Setup"}
            </strong>
          </div>
        </div>
      </div>

      {/* Main Split View: Active Tender Inspector + Right AI Answer & Missing Docs */}
      <div className="split-dashboard">
        <div style={{ display: "grid", gap: 16 }}>
          {active ? (
            <div className="card">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  gap: 12,
                  flexWrap: "wrap",
                  marginBottom: 14,
                }}
              >
                <div>
                  <div style={{ display: "flex", gap: 8, marginBottom: 8, flexWrap: "wrap" }}>
                    <span className="pill pill-blue">{formatCategoryLabel(active.category)}</span>
                    <span className="pill pill-emerald">{active.status.toUpperCase()}</span>
                    {active.is_msme_exempt && (
                      <span className="pill pill-amber">MSME EMD Exempt</span>
                    )}
                  </div>
                  <h2 style={{ margin: "0 0 6px", fontSize: 20, color: "#08242b" }}>
                    {active.title}
                  </h2>
                  <div style={{ fontSize: 13, color: "#64748b" }}>
                    {active.issuing_authority || active.portal_slug} · Ref{" "}
                    <span className="mono">{active.reference_number}</span> · Deadline:{" "}
                    <strong>{formatShortDate(active.deadline_at)}</strong>
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    className="btn btn-secondary"
                    type="button"
                    onClick={() => onOpenTenderDetail(active, "documents")}
                  >
                    Upload RFP
                  </button>
                  <button
                    className="btn btn-primary"
                    type="button"
                    onClick={() => onOpenTenderDetail(active, "overview")}
                  >
                    Open Workspace →
                  </button>
                </div>
              </div>

              <div className="detail-grid-2" style={{ marginBottom: 16 }}>
                <div
                  style={{
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    borderRadius: 12,
                    padding: 14,
                  }}
                >
                  <div style={{ fontSize: 12, fontWeight: 700, color: "#475569", marginBottom: 10 }}>
                    KEY FINANCIALS
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    <div>
                      <div style={{ fontSize: 11, color: "#64748b" }}>Estimated Cost</div>
                      <strong className="mono" style={{ fontSize: 15 }}>
                        {formatInrCompact(active.estimated_value_inr)}
                      </strong>
                    </div>
                    <div>
                      <div style={{ fontSize: 11, color: "#64748b" }}>EMD Amount</div>
                      <strong className="mono" style={{ fontSize: 15 }}>
                        {active.is_msme_exempt && org?.is_msme_registered
                          ? "₹0 (MSME Waived)"
                          : formatInrCompact(active.emd_amount_inr)}
                      </strong>
                    </div>
                    <div>
                      <div style={{ fontSize: 11, color: "#64748b" }}>State / Region</div>
                      <strong style={{ fontSize: 13 }}>
                        {active.location_state || "Pan-India"}
                      </strong>
                    </div>
                    <div>
                      <div style={{ fontSize: 11, color: "#64748b" }}>Portal Source</div>
                      <strong style={{ fontSize: 13 }}>{active.portal_slug}</strong>
                    </div>
                  </div>
                </div>

                <div
                  style={{
                    background: eligibility?.eligible ? "#f0fdf4" : "#fffbeb",
                    border: `1px solid ${eligibility?.eligible ? "#bbf7d0" : "#fde68a"}`,
                    borderRadius: 12,
                    padding: 14,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: 8,
                    }}
                  >
                    <strong style={{ fontSize: 14, color: "#08242b" }}>Eligibility Status</strong>
                    <span
                      className={`pill ${eligibility?.eligible ? "pill-emerald" : "pill-amber"}`}
                    >
                      {eligibility?.eligible ? "Eligible" : "Needs Review"}
                    </span>
                  </div>
                  <div style={{ display: "grid", gap: 6, fontSize: 12.5 }}>
                    {(eligibility?.checks ?? []).slice(0, 3).map((chk) => (
                      <div key={chk.code} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <CheckCircle2
                          size={14}
                          color={chk.status === "matched" ? "#16a34a" : "#d97706"}
                        />
                        <span>{chk.label}</span>
                      </div>
                    ))}
                  </div>
                  <div
                    style={{
                      marginTop: 10,
                      height: 8,
                      borderRadius: 999,
                      background: "rgba(15,23,42,0.08)",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${eligibility?.overall_score ?? 0}%`,
                        height: "100%",
                        background: eligibility?.eligible ? "#16a34a" : "#d97706",
                      }}
                    />
                  </div>
                  <div
                    className="mono"
                    style={{ fontSize: 11, textAlign: "right", marginTop: 4, fontWeight: 600 }}
                  >
                    {eligibility?.overall_score ?? 0}% Match
                  </div>
                </div>
              </div>

              <form onSubmit={handleAskQuick} style={{ display: "flex", gap: 8 }}>
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about this tender (e.g. What is minimum turnover or EMD?)"
                  style={{
                    flex: 1,
                    border: "1px solid #cbd5e1",
                    borderRadius: 10,
                    padding: "10px 14px",
                  }}
                />
                <button className="btn btn-primary" disabled={asking} type="submit">
                  <Send size={15} /> {asking ? "Searching..." : "Ask AI"}
                </button>
              </form>
            </div>
          ) : (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Ready to discover or analyze a tender?</h3>
              <p style={{ color: "#64748b", fontSize: 14 }}>
                Browse live portal tenders across categories or drop any Tender NIT / RFP PDF for
                instant requirement extraction, eligibility scoring, and Bid Packet generation.
              </p>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <button className="btn btn-primary" type="button" onClick={() => onNavigate("upload")}>
                  <FileUp size={15} /> Upload &amp; Analyze PDF →
                </button>
                <button className="btn btn-secondary" type="button" onClick={() => onNavigate("tenders")}>
                  <Search size={15} /> Browse Live Tenders
                </button>
              </div>
            </div>
          )}

          {/* Personalized Suggested Tenders strip */}
          <div className="card">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 12,
              }}
            >
              <strong style={{ fontSize: 15 }}>
                Recommended for {org?.name ?? "Your Organization"}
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
            <div style={{ display: "grid", gap: 10 }}>
              {(suggestions.length ? suggestions.slice(0, 3) : tenders.slice(0, 3).map((t) => ({ tender: t, score: 0, reason: formatCategoryLabel(t.category) }))).map(
                ({ tender, reason }) => (
                  <div
                    key={tender.id}
                    onClick={() => onSelectTender(tender)}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                      padding: 12,
                      borderRadius: 10,
                      border: `1px solid ${active?.id === tender.id ? "#0a6e62" : "#cfe0de"}`,
                      background: active?.id === tender.id ? "#e6f4f0" : "#fff",
                      cursor: "pointer",
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, fontSize: 14 }}>{tender.title}</div>
                      <div style={{ fontSize: 12, color: "#64748b", marginTop: 2 }}>{reason}</div>
                    </div>
                    <span className="pill pill-slate">{formatShortDate(tender.deadline_at)}</span>
                  </div>
                ),
              )}
            </div>
          </div>
        </div>

        {/* Right AI Answer + Missing Documents Rail */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 12,
              }}
            >
              <strong style={{ display: "flex", alignItems: "center", gap: 6, color: "#08695c" }}>
                <Sparkles size={16} /> AI Answer
              </strong>
              <button
                type="button"
                onClick={() => onNavigate("ask-ai")}
                style={{ border: 0, background: "none", color: "#08695c", fontSize: 12, fontWeight: 600 }}
              >
                Full AI View →
              </button>
            </div>

            {ragError && <div className="notice-banner notice-error">{ragError}</div>}

            {ragRes ? (
              <div style={{ display: "grid", gap: 12 }}>
                <div
                  style={{
                    background: ragRes.status === "answered" ? "#eef6f4" : "#fffbeb",
                    border: `1px solid ${ragRes.status === "answered" ? "#bddad3" : "#fde68a"}`,
                    borderRadius: 10,
                    padding: 12,
                    fontSize: 13.5,
                    lineHeight: 1.5,
                  }}
                >
                  {ragRes.answer}
                </div>
                {ragRes.citations.slice(0, 2).map((cit, idx) => (
                  <div
                    key={idx}
                    style={{
                      border: "1px solid #e2e8f0",
                      borderRadius: 10,
                      padding: 10,
                      fontSize: 12,
                      background: "#f8fafc",
                    }}
                  >
                    <div className="mono" style={{ fontWeight: 600, color: "#08695c", marginBottom: 4 }}>
                      Page {cit.page_number}
                      {cit.section_path ? ` · ${cit.section_path}` : ""}
                    </div>
                    <div style={{ color: "#475569" }}>{cit.quote}</div>
                  </div>
                ))}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: "#64748b", lineHeight: 1.5 }}>
                Ask a compliance question using the box on the left after uploading a tender PDF to
                see page-cited evidence here.
              </p>
            )}
          </div>

          <div
            className="card"
            style={{
              background: missingDocs.length ? "#fef2f2" : "#f0fdf4",
              borderColor: missingDocs.length ? "#fecaca" : "#bbf7d0",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 8,
              }}
            >
              <strong
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  color: missingDocs.length ? "#991b1b" : "#166534",
                }}
              >
                <AlertTriangle size={16} />
                {missingDocs.length ? "Missing Documents" : "Bid Checklist Status"}
              </strong>
              <span className={`pill ${missingDocs.length ? "pill-red" : "pill-emerald"}`}>
                {bidPacket
                  ? missingDocs.length
                    ? `${missingDocs.length} missing`
                    : `${bidPacket.completeness_score}% Ready`
                  : "Generate Packet"}
              </span>
            </div>

            {missingDocs.length > 0 ? (
              <ul style={{ margin: "0 0 12px", paddingLeft: 18, fontSize: 13, color: "#7f1d1d" }}>
                {missingDocs.map((d) => (
                  <li key={d.doc_code}>{d.doc_name}</li>
                ))}
              </ul>
            ) : (
              <p style={{ margin: "0 0 12px", fontSize: 13, color: "#475569" }}>
                {bidPacket
                  ? "All required compliance documents matched against your Company Vault."
                  : "Run the Bid Document Checklist Maker to extract mandatory forms and export PDF/DOCX."}
              </p>
            )}

            <button
              className="btn btn-secondary"
              type="button"
              style={{ width: "100%" }}
              onClick={() =>
                active ? onOpenTenderDetail(active, "requirements") : onNavigate("settings")
              }
            >
              {active ? "Open Checklist & Bid Maker →" : "Complete Company Vault →"}
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
