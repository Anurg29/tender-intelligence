import { FormEvent, useState } from "react";
import { BookOpenCheck, Send, Sparkles } from "lucide-react";
import { apiClient } from "../../lib/api-client";
import type { RagQueryResponse, Tender } from "../../types/api";

interface Props {
  tenders: Tender[];
  selectedTenderId: string;
  onSelectTenderId: (id: string) => void;
}

const SAMPLE_QUESTIONS = [
  "What is the minimum average annual turnover required?",
  "What is the EMD amount and is MSME exemption allowed?",
  "List the mandatory documents required for bid submission.",
];

export function AskAiView({ tenders, selectedTenderId, onSelectTenderId }: Props) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RagQueryResponse | null>(null);

  async function ask(qText: string) {
    if (!qText.trim()) return;
    setQuestion(qText);
    setBusy(true);
    setError("");
    try {
      const res = await apiClient.queryRag({
        tender_id: selectedTenderId || null,
        question: qText.trim(),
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
        <h1 style={{ margin: 0, fontSize: 24, color: "#0f1e3e" }}>Ask AI About Any Tender</h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          Hybrid <span className="mono">pgvector</span> + Full-Text Search with fail-closed page
          citations.
        </p>
      </div>

      <div className="card" style={{ display: "grid", gap: 14 }}>
        <label className="field">
          Scope to Tender Document (optional)
          <select
            value={selectedTenderId}
            onChange={(e) => onSelectTenderId(e.target.value)}
          >
            <option value="">All Organization Tenders</option>
            {tenders.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.reference_number})
              </option>
            ))}
          </select>
        </label>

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
            placeholder="Ask anything about this tender..."
            style={{
              flex: 1,
              border: "1px solid #cbd5e1",
              borderRadius: 10,
              padding: "11px 14px",
            }}
          />
          <button className="btn btn-primary" disabled={busy} type="submit">
            <Send size={15} /> {busy ? "Searching..." : "Ask AI"}
          </button>
        </form>
      </div>

      {error && <div className="notice-banner notice-error">{error}</div>}

      {result && (
        <div className="split-dashboard">
          <div className="card" style={{ background: "#f5f3ff", borderColor: "#c4b5fd" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
              <BookOpenCheck size={18} color="#4f46e5" />
              <strong>AI Compliance Answer</strong>
              <span
                className={`pill ${
                  result.status === "answered" ? "pill-emerald" : "pill-amber"
                }`}
              >
                {result.status}
              </span>
            </div>
            <p style={{ margin: 0, lineHeight: 1.65, fontSize: 15 }}>{result.answer}</p>
          </div>

          <div className="card">
            <strong style={{ display: "block", marginBottom: 10 }}>
              Source References ({result.citations.length})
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
                  <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: "#1e40af" }}>
                    Source: Page {cit.page_number}
                    {cit.section_path ? ` · ${cit.section_path}` : ""}
                  </div>
                  <p style={{ margin: "6px 0 0", fontSize: 13, color: "#334155" }}>{cit.quote}</p>
                </div>
              ))}
              {!result.citations.length && (
                <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
                  No matching document chunks found. Upload a tender PDF first.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
