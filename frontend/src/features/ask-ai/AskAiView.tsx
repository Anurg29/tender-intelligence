import { FormEvent, useEffect, useState } from "react";
import { AlertTriangle, BookOpenCheck, Scale, Send, ShieldAlert, Sparkles } from "lucide-react";
import { apiClient } from "../../lib/api-client";
import type { DocumentRecord, RagQueryResponse, Tender } from "../../types/api";

interface Props {
  tenders: Tender[];
  selectedTenderId: string;
  onSelectTenderId: (id: string) => void;
}

const SAMPLE_QUESTIONS = [
  "What is the minimum average annual turnover required?",
  "What is the EMD amount and does MSME Udyam exemption apply?",
  "List the mandatory documents and blacklisting undertaking rules.",
];

export function AskAiView({ tenders, selectedTenderId, onSelectTenderId }: Props) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RagQueryResponse | null>(null);
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [selectedDocVersionId, setSelectedDocVersionId] = useState("");

  useEffect(() => {
    setSelectedDocVersionId("");
    setDocs([]);
    if (!selectedTenderId) return;
    let active = true;
    setLoadingDocs(true);
    apiClient
      .listDocuments(selectedTenderId)
      .then((list) => {
        if (active) setDocs(list);
      })
      .catch(() => {
        if (active) setDocs([]);
      })
      .finally(() => {
        if (active) setLoadingDocs(false);
      });
    return () => {
      active = false;
    };
  }, [selectedTenderId]);

  async function ask(qText: string) {
    const trimmed = qText.trim();
    if (trimmed.length < 3) {
      setError("Please enter at least 3 characters for your question.");
      return;
    }
    setQuestion(qText);
    setBusy(true);
    setError("");
    try {
      const res = await apiClient.queryRag({
        tender_id: selectedTenderId || null,
        question: trimmed,
        document_version_ids: selectedDocVersionId ? [selectedDocVersionId] : undefined,
        max_citations: 5,
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "RAG retrieval failed");
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(question);
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#08242b" }}>
          Ask AI Procurement &amp; Compliance Agent
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          Guarded <span className="mono">Groq / Gemini / Extractive</span> synthesis with Indian
          Public Procurement rules (<span className="mono">GFR 2017</span>) &amp; fail-closed
          citations.
        </p>
      </div>

      <div className="card" style={{ display: "grid", gap: 14 }}>
        <label className="field">
          Scope to Tender Document (optional)
          <select value={selectedTenderId} onChange={(e) => onSelectTenderId(e.target.value)}>
            <option value="">All Organization Tenders</option>
            {tenders.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.reference_number})
              </option>
            ))}
          </select>
        </label>

        {selectedTenderId && !loadingDocs && docs.some((d) => d.current_version_id) && (
          <label className="field">
            Scope to Specific Uploaded PDF (optional)
            <select
              value={selectedDocVersionId}
              onChange={(e) => setSelectedDocVersionId(e.target.value)}
            >
              <option value="">All uploaded PDFs on this tender ({docs.length})</option>
              {docs
                .filter((d) => d.current_version_id)
                .map((d) => (
                  <option key={d.id} value={d.current_version_id ?? ""}>
                    {d.filename} ({d.chunk_count} chunks)
                  </option>
                ))}
            </select>
          </label>
        )}

        {selectedTenderId && !loadingDocs && docs.length === 0 && (
          <p style={{ margin: 0, fontSize: 12.5, color: "#92400e" }}>
            No PDF document is uploaded for this tender yet. Upload one in the tender&apos;s{" "}
            <strong>Documents</strong> tab for page-cited answers.
          </p>
        )}

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {SAMPLE_QUESTIONS.map((sq) => (
            <button
              key={sq}
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: 12, padding: "6px 10px" }}
              onClick={() => void ask(sq)}
            >
              <Sparkles size={13} /> {sq}
            </button>
          ))}
        </div>

        <form onSubmit={onSubmit} style={{ display: "flex", gap: 10 }}>
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            minLength={3}
            placeholder="Ask anything about eligibility, turnover, EMD law, or required docs..."
            style={{
              flex: 1,
              border: "1px solid #cbd5e1",
              borderRadius: 10,
              padding: "11px 14px",
            }}
          />
          <button className="btn btn-primary" disabled={busy} type="submit">
            <Send size={15} /> {busy ? "Analyzing..." : "Ask Agent"}
          </button>
        </form>
      </div>

      {error && <div className="notice-banner notice-error">{error}</div>}

      {result && (
        <div className="split-dashboard">
          <div style={{ display: "grid", gap: 16 }}>
            <div className="card" style={{ background: "#eef6f4", borderColor: "#c4b5fd" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  flexWrap: "wrap",
                  marginBottom: 10,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <BookOpenCheck size={18} color="#0a6e62" />
                  <strong>Structured Agent Answer</strong>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <span
                    className={`pill ${
                      result.status === "answered" ? "pill-emerald" : "pill-amber"
                    }`}
                  >
                    {result.status}
                  </span>
                  {result.provider_used && (
                    <span className="pill pill-slate mono">{result.provider_used}</span>
                  )}
                </div>
              </div>

              <p style={{ margin: "0 0 12px", lineHeight: 1.65, fontSize: 15 }}>{result.answer}</p>

              {result.summary_points && result.summary_points.length > 0 && (
                <div
                  style={{
                    background: "rgba(255,255,255,0.75)",
                    borderRadius: 10,
                    padding: 12,
                    border: "1px solid #b5ddd4",
                  }}
                >
                  <strong style={{ fontSize: 12, color: "#4338ca", display: "block", marginBottom: 6 }}>
                    KEY TAKEAWAYS FROM DOCUMENT
                  </strong>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, display: "grid", gap: 4 }}>
                    {result.summary_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                </div>
              )}

              {result.guardrail_flags && result.guardrail_flags.length > 0 && (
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
                  <span className="mono">{result.guardrail_flags.join(", ")}</span>
                </div>
              )}
            </div>

            {result.compliance_rules && result.compliance_rules.length > 0 && (
              <div className="card">
                <strong
                  style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 10 }}
                >
                  <Scale size={16} color="#08695c" /> Applicable Procurement Laws &amp; Rules
                </strong>
                <div style={{ display: "grid", gap: 10 }}>
                  {result.compliance_rules.map((rule) => (
                    <div
                      key={rule.rule_code}
                      style={{
                        padding: 12,
                        borderRadius: 10,
                        background: "#eef6f4",
                        border: "1px solid #b5ddd4",
                      }}
                    >
                      <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                        <span className="pill pill-blue mono">{rule.rule_code}</span>
                        <strong style={{ fontSize: 13 }}>{rule.title}</strong>
                      </div>
                      <p style={{ margin: 0, fontSize: 12.5, color: "#334155", lineHeight: 1.5 }}>
                        {rule.explanation}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {result.warnings && result.warnings.length > 0 && (
              <div className="card" style={{ background: "#fffbeb", borderColor: "#fde68a" }}>
                <strong style={{ display: "flex", alignItems: "center", gap: 6, color: "#92400e" }}>
                  <AlertTriangle size={16} /> Compliance Warnings
                </strong>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 13, color: "#78350f" }}>
                  {result.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="card">
            <strong style={{ display: "block", marginBottom: 10 }}>
              Verified Page Citations ({result.citations.length})
            </strong>
            <div style={{ display: "grid", gap: 10 }}>
              {result.citations.map((cit, i) => (
                <div
                  key={i}
                  style={{
                    padding: 12,
                    borderRadius: 10,
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                  }}
                >
                  <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: "#08695c" }}>
                    Source: Page {cit.page_number}
                    {cit.section_path ? ` · ${cit.section_path}` : ""}
                  </div>
                  <p style={{ margin: "6px 0 0", fontSize: 13, color: "#334155" }}>{cit.quote}</p>
                </div>
              ))}
              {!result.citations.length && (
                <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
                  No verified citations matched this query. Upload a tender PDF or rephrase.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
