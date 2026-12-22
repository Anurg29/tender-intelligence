import { FormEvent, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Award,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiClient } from "../../lib/api-client";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "../../lib/formatters";
import type {
  AnalyzeUploadResult,
  BidPacket,
  DocumentRecord,
  ExtractedRequirement,
  Organization,
  OrganizationTier,
  RagQueryResponse,
  Tender,
  TenderEligibility,
} from "../../types/api";

interface Props {
  tender: Tender;
  org: Organization | null;
  initialTab?: string;
  initialAnalysis?: AnalyzeUploadResult | null;
  onBack: () => void;
  onOpenVault: () => void;
}

type DetailTab = "overview" | "requirements" | "eligibility" | "documents" | "qa";

export function TenderDetailView({
  tender,
  org,
  initialTab = "overview",
  initialAnalysis = null,
  onBack,
  onOpenVault,
}: Props) {
  const [tab, setTab] = useState<DetailTab>((initialTab as DetailTab) || "overview");
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [eligibility, setEligibility] = useState<TenderEligibility | null>(
    initialAnalysis?.tender.id === tender.id ? initialAnalysis.eligibility : null,
  );
  const [packet, setPacket] = useState<BidPacket | null>(
    initialAnalysis?.tender.id === tender.id ? initialAnalysis.bid_packet : null,
  );
  const [requirements, setRequirements] = useState<ExtractedRequirement[]>(
    initialAnalysis?.tender.id === tender.id ? initialAnalysis.extracted_requirements : [],
  );
  const [aiBrief, setAiBrief] = useState<RagQueryResponse | null>(
    initialAnalysis?.tender.id === tender.id ? (initialAnalysis.ai_brief ?? null) : null,
  );
  const [tierOverride, setTierOverride] = useState<OrganizationTier>(
    org?.organization_tier ?? "msme",
  );
  const [customNotes, setCustomNotes] = useState("");
  const [uploading, setUploading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState<"" | "pdf" | "docx">("");
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [ragRes, setRagRes] = useState<RagQueryResponse | null>(null);
  const [banner, setBanner] = useState(
    initialAnalysis?.tender.id === tender.id
      ? `PDF analyzed (${initialAnalysis.pages_parsed} pages, ${initialAnalysis.chunks_indexed} chunks indexed, ${initialAnalysis.eligibility.overall_score}% match).`
      : "",
  );
  const [err, setErr] = useState("");

  useEffect(() => {
    setErr("");
    if (initialAnalysis?.tender.id !== tender.id) {
      setBanner("");
      setAiBrief(null);
    }
    Promise.all([
      apiClient.listDocuments(tender.id),
      apiClient.getEligibility(tender.id),
      apiClient.getBid(tender.id).catch(() => null),
      apiClient.getTenderRequirements(tender.id).catch(() => ({ tender_id: tender.id, items: [] })),
    ])
      .then(([d, el, b, reqs]) => {
        setDocs(d);
        setEligibility(el);
        setPacket(b);
        if (reqs.items.length > 0 || initialAnalysis?.tender.id !== tender.id) {
          setRequirements(reqs.items);
        }
      })
      .catch((e) => setErr(e instanceof Error ? e.message : "Failed to load tender data"));
  }, [tender.id, initialAnalysis]);

  async function handlePdfUpload(file: File | null) {
    if (!file) return;
    setUploading(true);
    setErr("");
    setBanner("");
    try {
      const res = await apiClient.uploadPdf(tender.id, file);
      setDocs((prev) => [res.document, ...prev.filter((d) => d.id !== res.document.id)]);
      setBanner(
        res.deduplicated
          ? `Matched existing PDF via SHA-256 (${res.document.chunk_count} active chunks).`
          : `Uploaded to Object Storage (${res.pages_parsed} pages, ${res.chunks_indexed} chunks indexed).`,
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : "PDF upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleDownloadDoc(doc: DocumentRecord) {
    try {
      const blob = await apiClient.downloadDocumentBlob(doc.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Download failed");
    }
  }

  async function handleGenerateBid() {
    setGenerating(true);
    setErr("");
    setBanner("");
    try {
      const generated = await apiClient.generateBid(tender.id, {
        organization_tier: tierOverride,
        custom_notes: customNotes.trim() || undefined,
      });
      setPacket(generated);
      setBanner(
        `Bid Packet built for ${generated.organization_tier.toUpperCase()} (${generated.completeness_score}% readiness).`,
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to generate Bid Packet");
    } finally {
      setGenerating(false);
    }
  }

  async function handleExport(format: "pdf" | "docx") {
    setExporting(format);
    setErr("");
    try {
      const blob = await apiClient.exportBidBlob(tender.id, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `bid-packet-${tender.reference_number}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : `Export ${format.toUpperCase()} failed`);
    } finally {
      setExporting("");
    }
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setAsking(true);
    setErr("");
    try {
      const res = await apiClient.queryRag({
        tender_id: tender.id,
        question: question.trim(),
        max_citations: 5,
      });
      setRagRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "RAG query failed");
    } finally {
      setAsking(false);
    }
  }

  const score = eligibility?.overall_score ?? 0;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div
        className="card"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <div>
          <button
            className="btn btn-secondary"
            type="button"
            onClick={onBack}
            style={{ padding: "6px 10px", fontSize: 12, marginBottom: 10 }}
          >
            <ArrowLeft size={14} /> Back to Tenders
          </button>
          <div style={{ display: "flex", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
            <span className="pill pill-blue">{formatCategoryLabel(tender.category)}</span>
            <span className="pill pill-emerald">{tender.status.toUpperCase()}</span>
            {tender.is_msme_exempt && <span className="pill pill-amber">MSME EMD Exempt</span>}
          </div>
          <h1 style={{ margin: "0 0 6px", fontSize: 22, color: "#0f1e3e" }}>{tender.title}</h1>
          <div style={{ fontSize: 13, color: "#64748b" }}>
            {tender.issuing_authority || tender.portal_slug} | Ref:{" "}
            <span className="mono">{tender.reference_number}</span>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            type="button"
            onClick={() => apiClient.recordActivity(tender.id, "saved").then(() => setBanner("Saved to your shortlist."))}
          >
            Save Tender
          </button>
          {!tender.tender_url.startsWith("https://uploaded.tender-intel.local") ? (
            <a
              href={tender.tender_url}
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary"
              style={{ textDecoration: "none" }}
            >
              Portal Notice <ExternalLink size={14} />
            </a>
          ) : (
            <span className="pill pill-slate">Uploaded PDF Document</span>
          )}
        </div>
      </div>

      {err && <div className="notice-banner notice-error">{err}</div>}
      {banner && <div className="notice-banner notice-info">{banner}</div>}

      <div className="card">
        <div className="tabs-bar">
          {(
            [
              ["overview", "Overview"],
              ["requirements", "Requirements & Bid Maker"],
              ["eligibility", "Eligibility Check"],
              ["documents", `Documents (${docs.length})`],
              ["qa", "Ask AI Q&A"],
            ] as Array<[DetailTab, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={`tab-btn ${tab === id ? "active" : ""}`}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "overview" && (
          <div className="detail-grid-2">
            <div style={{ display: "grid", gap: 12 }}>
              <h3 style={{ margin: 0 }}>Key Tender Parameters</h3>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div className="card" style={{ padding: 12, background: "#f8fafc" }}>
                  <div style={{ fontSize: 12, color: "#64748b" }}>Estimated Value</div>
                  <strong className="mono">{formatInrCompact(tender.estimated_value_inr)}</strong>
                </div>
                <div className="card" style={{ padding: 12, background: "#f8fafc" }}>
                  <div style={{ fontSize: 12, color: "#64748b" }}>EMD Deposit</div>
                  <strong className="mono">{formatInrCompact(tender.emd_amount_inr)}</strong>
                </div>
                <div className="card" style={{ padding: 12, background: "#f8fafc" }}>
                  <div style={{ fontSize: 12, color: "#64748b" }}>Submission Deadline</div>
                  <strong>{formatShortDate(tender.deadline_at)}</strong>
                </div>
                <div className="card" style={{ padding: 12, background: "#f8fafc" }}>
                  <div style={{ fontSize: 12, color: "#64748b" }}>State / City</div>
                  <strong>
                    {[tender.location_city, tender.location_state].filter(Boolean).join(", ") ||
                      "All India"}
                  </strong>
                </div>
              </div>
            </div>

            <div style={{ display: "grid", gap: 14 }}>
              <div className="card" style={{ background: "#f8fafc" }}>
                <h3 style={{ margin: "0 0 10px" }}>Next Action Workflow</h3>
                <ol style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: "grid", gap: 8 }}>
                  <li>
                    Upload the tender RFP PDF under <strong>Documents</strong> (stored in Object
                    Storage &amp; indexed to <span className="mono">pgvector</span>).
                  </li>
                  <li>
                    Run <strong>Eligibility Check</strong> against your MSME or Enterprise Vault.
                  </li>
                  <li>
                    Click <strong>Requirements &amp; Bid Maker</strong> to review extracted clauses
                    and export a ready <strong>PDF / Word DOCX</strong> submission packet.
                  </li>
                </ol>
              </div>

              {aiBrief && (
                <div className="card" style={{ background: "#eff6ff", borderColor: "#bfdbfe" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 8 }}>
                    <Sparkles size={15} color="#1e40af" />
                    <strong style={{ fontSize: 14, color: "#1e40af" }}>
                      AI Document Brief ({aiBrief.provider_used || "grounded"})
                    </strong>
                  </div>
                  <p style={{ margin: "0 0 8px", fontSize: 13, lineHeight: 1.5, color: "#0f172a" }}>
                    {aiBrief.answer}
                  </p>
                  {aiBrief.compliance_rules && aiBrief.compliance_rules.length > 0 && (
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {aiBrief.compliance_rules.map((r) => (
                        <span key={r.rule_code} className="pill pill-blue">
                          <Scale size={12} /> {r.rule_code}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "requirements" && (
          <div style={{ display: "grid", gap: 16 }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                flexWrap: "wrap",
                background: "#f8fafc",
                padding: 14,
                borderRadius: 12,
                border: "1px solid #e2e8f0",
              }}
            >
              <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <label style={{ fontSize: 13, fontWeight: 600 }}>
                  Entity Track:{" "}
                  <select
                    value={tierOverride}
                    onChange={(e) => setTierOverride(e.target.value as OrganizationTier)}
                    style={{
                      marginLeft: 6,
                      padding: "6px 10px",
                      borderRadius: 8,
                      border: "1px solid #cbd5e1",
                    }}
                  >
                    <option value="msme">MSME / Small Business</option>
                    <option value="partnership">Partnership / LLP</option>
                    <option value="enterprise">Large Enterprise</option>
                  </select>
                </label>
                <button
                  className="btn btn-primary"
                  type="button"
                  disabled={generating}
                  onClick={handleGenerateBid}
                >
                  <Sparkles size={15} />{" "}
                  {generating ? "Generating..." : packet ? "Rebuild Bid Packet" : "Generate Bid Packet"}
                </button>
              </div>

              {packet && (
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    className="btn btn-secondary"
                    type="button"
                    disabled={exporting === "pdf"}
                    onClick={() => handleExport("pdf")}
                  >
                    <Download size={14} /> {exporting === "pdf" ? "Exporting..." : "Download PDF"}
                  </button>
                  <button
                    className="btn btn-emerald"
                    type="button"
                    disabled={exporting === "docx"}
                    onClick={() => handleExport("docx")}
                  >
                    <Download size={14} /> {exporting === "docx" ? "Exporting..." : "Download DOCX"}
                  </button>
                </div>
              )}
            </div>

            <label className="field">
              Custom Covering Notes (included in your generated Bid Packet)
              <input
                value={customNotes}
                onChange={(e) => setCustomNotes(e.target.value)}
                placeholder="Optional delivery timeline or technical compliance note..."
              />
            </label>

            {requirements.length > 0 && (
              <div className="card" style={{ background: "#f8fafc", display: "grid", gap: 10 }}>
                <strong style={{ fontSize: 15, color: "#0f1e3e" }}>
                  Extracted PDF Clause Requirements &amp; Risk Signals ({requirements.length})
                </strong>
                <div style={{ display: "grid", gap: 8 }}>
                  {requirements.map((req, idx) => (
                    <div
                      key={`${req.title}-${idx}`}
                      style={{
                        background: "#fff",
                        border: "1px solid #e2e8f0",
                        borderRadius: 10,
                        padding: 12,
                        display: "grid",
                        gap: 4,
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 8,
                          flexWrap: "wrap",
                        }}
                      >
                        <strong style={{ fontSize: 13.5, display: "flex", alignItems: "center", gap: 6 }}>
                          {req.severity === "risk" ? (
                            <AlertTriangle size={14} color="#dc2626" />
                          ) : (
                            <CheckCircle2 size={14} color="#16a34a" />
                          )}
                          {req.title}
                        </strong>
                        <div style={{ display: "flex", gap: 6 }}>
                          <span
                            className={`pill ${
                              req.severity === "risk"
                                ? "pill-red"
                                : req.severity === "mandatory"
                                  ? "pill-blue"
                                  : "pill-slate"
                            }`}
                          >
                            {req.severity.toUpperCase()}
                          </span>
                          <span className="pill pill-slate mono">Page {req.page_number}</span>
                        </div>
                      </div>
                      <p style={{ margin: 0, fontSize: 12.5, color: "#475569", lineHeight: 1.45 }}>
                        {req.detail}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {packet ? (
              <div style={{ display: "grid", gap: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <h3 style={{ margin: 0 }}>Required Tender Documents Checklist</h3>
                  <span className="pill pill-blue mono">
                    Readiness: {packet.completeness_score}%
                  </span>
                </div>

                <div style={{ overflowX: "auto" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                    <thead>
                      <tr style={{ background: "#f1f5f9", textAlign: "left" }}>
                        <th style={{ padding: 10 }}>Document Needed</th>
                        <th style={{ padding: 10 }}>Status</th>
                        <th style={{ padding: 10 }}>Citation</th>
                        <th style={{ padding: 10 }}>Guidance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {packet.required_documents.map((item) => (
                        <tr key={item.doc_code} style={{ borderBottom: "1px solid #e2e8f0" }}>
                          <td style={{ padding: 10, fontWeight: 600 }}>{item.doc_name}</td>
                          <td style={{ padding: 10 }}>
                            <span
                              className={`pill ${
                                item.status === "missing" ? "pill-red" : "pill-emerald"
                              }`}
                            >
                              {item.status.toUpperCase()}
                            </span>
                          </td>
                          <td className="mono" style={{ padding: 10, fontSize: 12 }}>
                            {item.citation_page ? `Page ${item.citation_page}` : "Policy Rule"}
                          </td>
                          <td style={{ padding: 10, color: "#475569" }}>{item.action_hint}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="detail-grid-2">
                  <div className="card" style={{ background: "#f8fafc" }}>
                    <h4 style={{ margin: "0 0 8px" }}>Generated Cover Letter</h4>
                    <pre
                      style={{
                        whiteSpace: "pre-wrap",
                        fontFamily: "inherit",
                        fontSize: 12.5,
                        margin: 0,
                        lineHeight: 1.5,
                      }}
                    >
                      {packet.generated_sections.cover_letter}
                    </pre>
                  </div>
                  <div className="card" style={{ background: "#f8fafc" }}>
                    <h4 style={{ margin: "0 0 8px" }}>EMD / MSME Exemption &amp; Undertaking</h4>
                    <p style={{ fontSize: 12.5, lineHeight: 1.5, marginTop: 0 }}>
                      {packet.generated_sections.emd_or_exemption_declaration}
                    </p>
                    <p style={{ fontSize: 12.5, lineHeight: 1.5, marginBottom: 0 }}>
                      {packet.generated_sections.non_blacklisting_undertaking}
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <p style={{ color: "#64748b", fontSize: 14 }}>
                Click <strong>Generate Bid Packet</strong> above to scan the indexed tender
                documents, list every certificate required, and pre-fill your submission forms.
              </p>
            )}
          </div>
        )}

        {tab === "eligibility" && eligibility && (
          <div style={{ display: "grid", gap: 18 }}>
            <div className="split-dashboard">
              <div className="card" style={{ display: "flex", gap: 20, alignItems: "center" }}>
                <div style={{ position: "relative", width: 112, height: 112, flexShrink: 0 }}>
                  <svg viewBox="0 0 36 36" width="112" height="112">
                    <path
                      d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                      fill="none"
                      stroke="#e2e8f0"
                      strokeWidth="3.2"
                    />
                    <path
                      d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                      fill="none"
                      stroke={eligibility.eligible ? "#16a34a" : "#d97706"}
                      strokeWidth="3.2"
                      strokeDasharray={`${score}, 100`}
                    />
                  </svg>
                  <div
                    className="mono"
                    style={{
                      position: "absolute",
                      inset: 0,
                      display: "grid",
                      placeItems: "center",
                      fontWeight: 700,
                      fontSize: 20,
                    }}
                  >
                    {score}%
                  </div>
                </div>

                <div style={{ display: "grid", gap: 8, flex: 1 }}>
                  {eligibility.checks.map((chk) => (
                    <div
                      key={chk.code}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 10,
                        fontSize: 13,
                      }}
                    >
                      <div>
                        <strong>{chk.label}</strong>
                        <div style={{ fontSize: 12, color: "#64748b" }}>{chk.detail}</div>
                      </div>
                      <span
                        className={`pill ${
                          chk.status === "matched"
                            ? "pill-emerald"
                            : chk.status === "warning"
                              ? "pill-amber"
                              : "pill-red"
                        }`}
                      >
                        {chk.status === "matched"
                          ? "Matched"
                          : chk.status === "warning"
                            ? "Review"
                            : "Not Met"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div
                className="card"
                style={{
                  background: eligibility.eligible ? "#f0fdf4" : "#fffbeb",
                  borderColor: eligibility.eligible ? "#bbf7d0" : "#fde68a",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                  <Award size={26} color={eligibility.eligible ? "#16a34a" : "#d97706"} />
                  <h3 style={{ margin: 0 }}>
                    {eligibility.eligible ? "You are Eligible!" : "Complete Profile Details"}
                  </h3>
                </div>
                <p style={{ fontSize: 13, color: "#334155", lineHeight: 1.5 }}>
                  {eligibility.summary}
                </p>
                <button className="btn btn-primary" type="button" onClick={onOpenVault}>
                  <ShieldCheck size={15} /> Update Company Vault
                </button>
              </div>
            </div>
          </div>
        )}

        {tab === "documents" && (
          <div style={{ display: "grid", gap: 16 }}>
            <div
              style={{
                border: "2px dashed #cbd5e1",
                borderRadius: 14,
                padding: 24,
                textAlign: "center",
                background: "#f8fafc",
              }}
            >
              <FileUp size={28} color="#1e40af" />
              <h3 style={{ margin: "8px 0 4px" }}>
                Upload Tender PDF (Supports 10k-page RFP Batched Indexing)
              </h3>
              <p style={{ margin: "0 0 14px", fontSize: 13, color: "#64748b" }}>
                Streams binary to Object Storage (<span className="mono">documents.storage_path</span>)
                and parses pages into <span className="mono">pgvector document_chunks</span>.
              </p>
              <label className="btn btn-primary">
                {uploading ? "Uploading & Indexing..." : "Choose PDF File"}
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  disabled={uploading}
                  style={{ display: "none" }}
                  onChange={(e) => handlePdfUpload(e.target.files?.[0] ?? null)}
                />
              </label>
            </div>

            <div style={{ display: "grid", gap: 10 }}>
              {docs.map((doc) => (
                <div
                  key={doc.id}
                  className="card"
                  style={{
                    padding: 14,
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                    flexWrap: "wrap",
                  }}
                >
                  <div>
                    <strong style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <FileText size={16} color="#1e40af" /> {doc.filename}
                    </strong>
                    <div className="mono" style={{ fontSize: 11.5, color: "#64748b", marginTop: 4 }}>
                      {doc.storage_path} · {doc.chunk_count} indexed chunks
                    </div>
                  </div>
                  <button
                    className="btn btn-secondary"
                    type="button"
                    onClick={() => handleDownloadDoc(doc)}
                  >
                    <Download size={14} /> View / Download
                  </button>
                </div>
              ))}
              {!docs.length && (
                <p style={{ color: "#64748b", fontSize: 13 }}>No documents attached to this tender yet.</p>
              )}
            </div>
          </div>
        )}

        {tab === "qa" && (
          <div style={{ display: "grid", gap: 16 }}>
            <form onSubmit={handleAsk} style={{ display: "flex", gap: 10 }}>
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask anything about eligibility, turnover, EMD, SLA, or penalty clauses..."
                style={{
                  flex: 1,
                  border: "1px solid #cbd5e1",
                  borderRadius: 10,
                  padding: "10px 14px",
                }}
              />
              <button className="btn btn-primary" disabled={asking} type="submit">
                <Send size={15} /> {asking ? "Answering..." : "Ask AI"}
              </button>
            </form>

            {ragRes && (
              <div style={{ display: "grid", gap: 12 }}>
                <div className="card" style={{ background: "#f5f3ff", borderColor: "#ddd6fe" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
                    <CheckCircle2 size={16} color="#4f46e5" />
                    <strong>Grounded Answer ({ragRes.status})</strong>
                  </div>
                  <p style={{ margin: 0, lineHeight: 1.6 }}>{ragRes.answer}</p>
                </div>
                {ragRes.citations.map((c, idx) => (
                  <div key={idx} className="card" style={{ padding: 14, background: "#f8fafc" }}>
                    <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: "#1e40af" }}>
                      Source: Page {c.page_number}
                      {c.section_path ? ` · ${c.section_path}` : ""} · score {c.score.toFixed(3)}
                    </div>
                    <p style={{ margin: "6px 0 0", fontSize: 13, color: "#334155" }}>{c.quote}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
