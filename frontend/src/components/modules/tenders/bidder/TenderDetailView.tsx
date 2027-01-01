"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Award,
  BookOpenCheck,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Scale,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiClient } from "@/lib/api/tenders/api-client";
import { queryKeys } from "@/lib/api/tenders/query-keys";
import { BoqQuotationTab } from "@/components/modules/tenders/bidder/BoqQuotationTab";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "@/lib/services/tenders/formatters";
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
} from "@/types/tenders/api";

interface Props {
  tender: Tender;
  org: Organization | null;
  initialTab?: string;
  initialAnalysis?: AnalyzeUploadResult | null;
  onBack: () => void;
  onOpenVault: () => void;
}

type DetailTab = "overview" | "requirements" | "eligibility" | "documents" | "qa" | "boq";

const SAMPLE_DOC_QUESTIONS = [
  "What is the minimum average annual turnover required?",
  "What is the EMD amount and does MSME exemption apply?",
  "List the mandatory documents and key eligibility criteria.",
];

export function TenderDetailView({
  tender,
  org,
  initialTab = "overview",
  initialAnalysis = null,
  onBack,
  onOpenVault,
}: Props) {
  const queryClient = useQueryClient();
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
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [docsError, setDocsError] = useState("");
  const [activeRagTenderId, setActiveRagTenderId] = useState(tender.id);
  const [selectedDocVersionId, setSelectedDocVersionId] = useState("");
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState<"" | "pdf" | "docx">("");
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [ragRes, setRagRes] = useState<RagQueryResponse | null>(null);
  const [banner, setBanner] = useState(
    initialAnalysis?.tender.id === tender.id
      ? `PDF analyzed (${initialAnalysis.pages_parsed} pages, ${initialAnalysis.chunks_indexed} clauses read, ${initialAnalysis.eligibility.overall_score}% match).`
      : "",
  );
  const [err, setErr] = useState("");

  const docsQuery = useQuery({
    queryKey: queryKeys.tenderDocs(tender.id),
    queryFn: () => apiClient.listDocuments(tender.id),
    staleTime: 30_000,
  });
  const eligibilityQuery = useQuery({
    queryKey: queryKeys.tenderEligibility(tender.id),
    queryFn: () => apiClient.getEligibility(tender.id),
    staleTime: 30_000,
  });
  const bidQuery = useQuery({
    queryKey: queryKeys.tenderBid(tender.id),
    queryFn: () => apiClient.getBid(tender.id),
    staleTime: 30_000,
    retry: false,
  });
  const requirementsQuery = useQuery({
    queryKey: queryKeys.tenderRequirements(tender.id),
    queryFn: () => apiClient.getTenderRequirements(tender.id),
    staleTime: 30_000,
  });

  const loadDocuments = useCallback(async () => {
    setLoadingDocs(true);
    setDocsError("");
    try {
      const list = await queryClient.fetchQuery({
        queryKey: queryKeys.tenderDocs(tender.id),
        queryFn: () => apiClient.listDocuments(tender.id),
        staleTime: 0,
      });
      setDocs((prev) => {
        const uploadedHere = prev.filter((d) => d.tender_id !== tender.id);
        const listIds = new Set(list.map((d) => d.id));
        return [...uploadedHere.filter((d) => !listIds.has(d.id)), ...list];
      });
    } catch (e) {
      setDocsError(e instanceof Error ? e.message : "Failed to load attached documents");
    } finally {
      setLoadingDocs(false);
    }
  }, [queryClient, tender.id]);

  useEffect(() => {
    if (docsQuery.data) {
      setDocs((prev) => {
        const uploadedHere = prev.filter((d) => d.tender_id !== tender.id);
        const listIds = new Set(docsQuery.data.map((d) => d.id));
        return [...uploadedHere.filter((d) => !listIds.has(d.id)), ...docsQuery.data];
      });
    }
    if (docsQuery.error) {
      setDocsError(
        docsQuery.error instanceof Error
          ? docsQuery.error.message
          : "Failed to load attached documents",
      );
    }
    setLoadingDocs(docsQuery.isLoading);
  }, [docsQuery.data, docsQuery.error, docsQuery.isLoading, tender.id]);

  useEffect(() => {
    if (eligibilityQuery.data) setEligibility(eligibilityQuery.data);
  }, [eligibilityQuery.data]);

  useEffect(() => {
    if (bidQuery.data) {
      setPacket(bidQuery.data);
    } else if (bidQuery.isError) {
      setPacket(initialAnalysis?.tender.id === tender.id ? initialAnalysis.bid_packet : null);
    }
  }, [bidQuery.data, bidQuery.isError, initialAnalysis, tender.id]);

  useEffect(() => {
    if (
      requirementsQuery.data &&
      (requirementsQuery.data.items.length > 0 || initialAnalysis?.tender.id !== tender.id)
    ) {
      setRequirements(requirementsQuery.data.items);
    }
  }, [requirementsQuery.data, initialAnalysis, tender.id]);

  useEffect(() => {
    setErr("");
    setQuestion("");
    setRagRes(null);
    setActiveRagTenderId(tender.id);
    setSelectedDocVersionId("");
    setDocs((prev) => prev.filter((d) => d.tender_id === tender.id));
    if (initialAnalysis?.tender.id !== tender.id) {
      setBanner("");
      setAiBrief(null);
    }
  }, [tender.id, initialAnalysis]);

  async function handlePdfUpload(file: File | null) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && !file.type.toLowerCase().includes("pdf")) {
      setErr("Please choose a valid .pdf tender document.");
      return;
    }
    setUploading(true);
    setErr("");
    setDocsError("");
    setBanner("");
    try {
      const res = await apiClient.analyzeUploadPdf(file);
      const uploadedDoc: DocumentRecord = {
        ...res.document,
        tender_id: res.tender.id,
      };
      setDocs((prev) => [uploadedDoc, ...prev.filter((d) => d.id !== uploadedDoc.id)]);
      setActiveRagTenderId(res.tender.id);
      setSelectedDocVersionId(uploadedDoc.current_version_id ?? "");
      if (res.ai_brief) {
        setAiBrief(res.ai_brief);
      }
      setRagRes(null);
      setBanner(
        res.deduplicated
          ? `This PDF was already uploaded (${uploadedDoc.chunk_count} readable clauses). Switch to Ask AI Q&A to query it.`
          : `Uploaded & ready: ${uploadedDoc.filename} (${res.pages_parsed} pages, ${res.chunks_indexed} clauses). Switch to Ask AI Q&A to query it.`,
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

  async function askQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
    if (trimmed.length < 3) {
      setErr("Please enter at least 3 characters for your question.");
      return;
    }
    const matchedDoc = selectedDocVersionId
      ? docs.find((d) => d.current_version_id === selectedDocVersionId)
      : undefined;
    const targetTenderId = matchedDoc?.tender_id ?? activeRagTenderId;
    setQuestion(rawQuestion);
    setAsking(true);
    setErr("");
    try {
      const res = await apiClient.queryRag({
        tender_id: targetTenderId,
        question: trimmed,
        document_version_ids: selectedDocVersionId ? [selectedDocVersionId] : undefined,
        max_citations: 5,
      });
      setRagRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not answer your question right now.");
    } finally {
      setAsking(false);
    }
  }

  function handleAsk(e: FormEvent) {
    e.preventDefault();
    void askQuestion(question);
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
          <h1 style={{ margin: "0 0 6px", fontSize: 22, color: "#0f172a" }}>{tender.title}</h1>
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
              ["boq", "BOQ & Quotation"],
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
                    Upload the tender RFP PDF under <strong>Documents</strong> (securely saved and
                    prepared for instant Q&amp;A).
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
                    <Sparkles size={15} color="#2563eb" />
                    <strong style={{ fontSize: 14, color: "#2563eb" }}>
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
                <strong style={{ fontSize: 15, color: "#0f172a" }}>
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
            {docsError && (
              <div
                className="notice-banner notice-error"
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}
              >
                <span>{docsError}</span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "4px 10px", fontSize: 12 }}
                  onClick={() => void loadDocuments()}
                >
                  Retry
                </button>
              </div>
            )}

            <div
              style={{
                border: "2px dashed #cbd5e1",
                borderRadius: 14,
                padding: 24,
                textAlign: "center",
                background: "#f8fafc",
              }}
            >
              <FileUp size={28} color="#2563eb" />
              <h3 style={{ margin: "8px 0 4px" }}>
                Upload Tender PDF (Supports Large RFP Documents)
              </h3>
              <p style={{ margin: "0 0 14px", fontSize: 13, color: "#64748b" }}>
                Securely uploads your tender notice, reads every page for eligibility rules, and
                connects directly to <strong>Ask AI Q&amp;A</strong>.
              </p>
              <div style={{ display: "flex", justifyContent: "center", gap: 10, flexWrap: "wrap" }}>
                <label className="btn btn-primary" style={{ opacity: uploading ? 0.7 : 1 }}>
                  {uploading ? "Uploading & Indexing..." : "Choose PDF File"}
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    disabled={uploading}
                    style={{ display: "none" }}
                    onChange={(e) => {
                      const file = e.target.files?.[0] ?? null;
                      e.target.value = "";
                      void handlePdfUpload(file);
                    }}
                  />
                </label>
                {docs.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setTab("qa")}
                  >
                    <Sparkles size={14} /> Ask AI about this document ?
                  </button>
                )}
              </div>
            </div>

            <div style={{ display: "grid", gap: 10 }}>
              {loadingDocs && !docs.length && (
                <p style={{ color: "#64748b", fontSize: 13 }}>Loading attached documents...</p>
              )}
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
                      <FileText size={16} color="#2563eb" /> {doc.filename}
                    </strong>
                    <div style={{ fontSize: 11.5, color: "#64748b", marginTop: 4 }}>
                      {doc.chunk_count} readable clauses
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button
                      className="btn btn-primary"
                      type="button"
                      onClick={() => {
                        setActiveRagTenderId(doc.tender_id);
                        setSelectedDocVersionId(doc.current_version_id ?? "");
                        setRagRes(null);
                        setTab("qa");
                      }}
                    >
                      <Sparkles size={14} /> Ask AI
                    </button>
                    <button
                      className="btn btn-secondary"
                      type="button"
                      onClick={() => handleDownloadDoc(doc)}
                    >
                      <Download size={14} /> View / Download
                    </button>
                  </div>
                </div>
              ))}
              {!loadingDocs && !docs.length && !docsError && (
                <p style={{ color: "#64748b", fontSize: 13 }}>No documents attached to this tender yet.</p>
              )}
            </div>
          </div>
        )}

        {tab === "qa" && (
          <div style={{ display: "grid", gap: 16 }}>
            {!docs.length && (
              <div
                className="card"
                style={{
                  background: "#fffbeb",
                  borderColor: "#fde68a",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                  flexWrap: "wrap",
                  padding: 14,
                }}
              >
                <span style={{ fontSize: 13, color: "#92400e" }}>
                  No PDF document is uploaded for this tender yet. Upload one in{" "}
                  <strong>Documents</strong> first so AI can answer with page citations.
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "6px 12px", fontSize: 12.5 }}
                  onClick={() => setTab("documents")}
                >
                  <FileUp size={14} /> Upload PDF
                </button>
              </div>
            )}

            {docs.some((d) => d.current_version_id) && (
              <label className="field" style={{ maxWidth: 420 }}>
                Scope to Uploaded Document
                <select
                  value={selectedDocVersionId}
                  onChange={(e) => {
                    const nextVersionId = e.target.value;
                    setSelectedDocVersionId(nextVersionId);
                    const matched = nextVersionId
                      ? docs.find((d) => d.current_version_id === nextVersionId)
                      : undefined;
                    if (matched) {
                      setActiveRagTenderId(matched.tender_id);
                    } else {
                      setActiveRagTenderId(docs[0]?.tender_id ?? tender.id);
                    }
                  }}
                >
                  <option value="">All uploaded documents ({docs.length})</option>
                  {docs
                    .filter((d) => d.current_version_id)
                    .map((d) => (
                      <option key={d.id} value={d.current_version_id ?? ""}>
                        {d.filename} ({d.chunk_count} clauses)
                      </option>
                    ))}
                </select>
              </label>
            )}

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {SAMPLE_DOC_QUESTIONS.map((sq) => (
                <button
                  key={sq}
                  type="button"
                  className="btn btn-secondary"
                  disabled={asking}
                  style={{ fontSize: 12, padding: "6px 10px" }}
                  onClick={() => void askQuestion(sq)}
                >
                  <Sparkles size={13} /> {sq}
                </button>
              ))}
            </div>

            <form onSubmit={handleAsk} style={{ display: "flex", gap: 10 }}>
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                minLength={3}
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
                <div className="card" style={{ background: "#eff6ff", borderColor: "#bfdbfe" }}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 8,
                      flexWrap: "wrap",
                      marginBottom: 8,
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <BookOpenCheck size={17} color="#2563eb" />
                      <strong>Grounded Answer</strong>
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <span
                        className={`pill ${
                          ragRes.status === "answered" ? "pill-emerald" : "pill-amber"
                        }`}
                      >
                        {ragRes.status}
                      </span>
                      {ragRes.provider_used && (
                        <span className="pill pill-slate mono">{ragRes.provider_used}</span>
                      )}
                    </div>
                  </div>
                  <p style={{ margin: 0, lineHeight: 1.6 }}>{ragRes.answer}</p>

                  {ragRes.summary_points && ragRes.summary_points.length > 0 && (
                    <div
                      style={{
                        marginTop: 10,
                        background: "rgba(255,255,255,0.78)",
                        borderRadius: 10,
                        padding: 12,
                        border: "1px solid #bfdbfe",
                      }}
                    >
                      <strong
                        style={{
                          fontSize: 12,
                          color: "#2563eb",
                          display: "block",
                          marginBottom: 6,
                        }}
                      >
                        KEY TAKEAWAYS FROM DOCUMENT
                      </strong>
                      <ul
                        style={{
                          margin: 0,
                          paddingLeft: 18,
                          fontSize: 13,
                          display: "grid",
                          gap: 4,
                        }}
                      >
                        {ragRes.summary_points.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {ragRes.guardrail_flags && ragRes.guardrail_flags.length > 0 && (
                    <div
                      style={{
                        marginTop: 10,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                        fontSize: 12,
                        color: "#b45309",
                      }}
                    >
                      <ShieldAlert size={14} /> Guardrails active:{" "}
                      <span className="mono">{ragRes.guardrail_flags.join(", ")}</span>
                    </div>
                  )}
                </div>

                {ragRes.compliance_rules && ragRes.compliance_rules.length > 0 && (
                  <div className="card">
                    <strong
                      style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 10 }}
                    >
                      <Scale size={16} color="#2563eb" /> Applicable Procurement Rules
                    </strong>
                    <div style={{ display: "grid", gap: 8 }}>
                      {ragRes.compliance_rules.map((rule) => (
                        <div
                          key={rule.rule_code}
                          style={{
                            padding: 10,
                            borderRadius: 10,
                            background: "#f8fafc",
                            border: "1px solid #e2e8f0",
                          }}
                        >
                          <div
                            style={{
                              display: "flex",
                              gap: 8,
                              alignItems: "center",
                              marginBottom: 4,
                            }}
                          >
                            <span className="pill pill-blue mono">{rule.rule_code}</span>
                            <strong style={{ fontSize: 13 }}>{rule.title}</strong>
                          </div>
                          <p
                            style={{
                              margin: 0,
                              fontSize: 12.5,
                              color: "#334155",
                              lineHeight: 1.5,
                            }}
                          >
                            {rule.explanation}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {ragRes.warnings && ragRes.warnings.length > 0 && (
                  <div className="card" style={{ background: "#fffbeb", borderColor: "#fde68a" }}>
                    <strong
                      style={{ display: "flex", alignItems: "center", gap: 6, color: "#92400e" }}
                    >
                      <AlertTriangle size={16} /> Warnings
                    </strong>
                    <ul
                      style={{
                        margin: "6px 0 0",
                        paddingLeft: 18,
                        fontSize: 13,
                        color: "#78350f",
                      }}
                    >
                      {ragRes.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {ragRes.citations.map((c, idx) => (
                  <div key={idx} className="card" style={{ padding: 14, background: "#f8fafc" }}>
                    <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: "#2563eb" }}>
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

        {tab === "boq" && (
          <BoqQuotationTab tenderId={tender.id} tenderRef={tender.reference_number} />
        )}
      </div>
    </div>
  );
}
