import { DragEvent, useRef, useState } from "react";
import {
  CheckCircle2,
  FileSearch,
  FileUp,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiClient } from "../../lib/api-client";
import type { AnalyzeUploadResult, OrganizationTier } from "../../types/api";

interface Props {
  defaultTier?: OrganizationTier;
  onAnalyzed: (result: AnalyzeUploadResult) => Promise<void>;
}

const STEPS = [
  { icon: FileUp, title: "1. Stream PDF", desc: "Upload large RFP / NIT PDFs safely to Object Storage." },
  { icon: FileSearch, title: "2. Extract Info", desc: "Auto-detect title, authority, value, EMD & MSME waiver." },
  { icon: Sparkles, title: "3. Index & Brief", desc: "Chunk & embed into pgvector + guarded AI executive summary." },
  { icon: Scale, title: "4. Laws & Checklist", desc: "Match GFR 2017 rules, requirements & missing vault docs." },
];

export function UploadAnalyzeView({ defaultTier = "msme", onAnalyzed }: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [customTitle, setCustomTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState("");

  async function processFile(file: File | null | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && !file.type.includes("pdf")) {
      setErr("Please upload a valid .pdf tender notice, NIT, or RFP document.");
      return;
    }
    setUploading(true);
    setErr("");
    try {
      const result = await apiClient.analyzeUploadPdf(file, {
        customTitle: customTitle.trim() || undefined,
        organizationTier: defaultTier,
      });
      await onAnalyzed(result);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to analyze tender PDF.");
    } finally {
      setUploading(false);
    }
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void processFile(e.dataTransfer.files?.[0]);
  }

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#0f1e3e" }}>
          Upload &amp; Analyze Tender Document
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13.5, color: "#64748b" }}>
          No manual URL entry or form filling needed — drop any government NIT or RFP PDF and get
          structured tender info, requirements, eligibility score, and a bid checklist.
        </p>
      </div>

      {err && <div className="notice-banner notice-error">{err}</div>}

      <div className="card" style={{ display: "grid", gap: 16 }}>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          style={{
            border: `2px dashed ${dragging ? "#2563eb" : "#cbd5e1"}`,
            background: dragging ? "#eff6ff" : "#f8fafc",
            borderRadius: 16,
            padding: "40px 24px",
            textAlign: "center",
            display: "grid",
            gap: 12,
            justifyItems: "center",
            transition: "all 150ms ease",
          }}
        >
          <div
            style={{
              width: 54,
              height: 54,
              borderRadius: 14,
              background: "#dbeafe",
              color: "#1e40af",
              display: "grid",
              placeItems: "center",
            }}
          >
            <FileUp size={26} />
          </div>
          <div>
            <strong style={{ fontSize: 17, color: "#0f1e3e", display: "block" }}>
              {uploading
                ? "Analyzing PDF, Extracting Clauses & Scoring Eligibility..."
                : "Drag & drop your Tender RFP / NIT PDF here"}
            </strong>
            <span style={{ fontSize: 13, color: "#64748b" }}>
              Supports small notices to multi-hundred-page RFPs via batched Object Storage indexing
            </span>
          </div>

          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            style={{ display: "none" }}
            disabled={uploading}
            onChange={(e) => {
              void processFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <button
            className="btn btn-primary"
            type="button"
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
          >
            <FileUp size={16} />
            {uploading ? "Running AI Pipeline..." : "Choose PDF Document"}
          </button>
        </div>

        <label className="field" style={{ maxWidth: 460 }}>
          Optional Work Title Override (leave blank to auto-extract from PDF)
          <input
            value={customTitle}
            onChange={(e) => setCustomTitle(e.target.value)}
            placeholder="e.g. Solar Streetlight Supply - Satara Division"
            disabled={uploading}
          />
        </label>
      </div>

      <div className="kpi-grid">
        {STEPS.map((st) => {
          const Icon = st.icon;
          return (
            <div key={st.title} className="card" style={{ padding: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                <Icon size={17} color="#1e40af" />
                <strong style={{ fontSize: 14, color: "#0f1e3e" }}>{st.title}</strong>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "#64748b", lineHeight: 1.45 }}>
                {st.desc}
              </p>
            </div>
          );
        })}
      </div>

      <div
        className="card"
        style={{
          background: "#f0fdf4",
          borderColor: "#bbf7d0",
          display: "flex",
          alignItems: "center",
          gap: 10,
          fontSize: 13,
          color: "#166534",
        }}
      >
        <ShieldCheck size={18} />
        <span>
          <CheckCircle2 size={14} style={{ verticalAlign: "text-bottom", marginRight: 4 }} />
          Anti-hallucination guardrails verify every number, page citation, and procurement rule
          directly against your uploaded PDF.
        </span>
      </div>
    </div>
  );
}
