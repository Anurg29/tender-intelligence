"use client";

import { DragEvent, useRef, useState } from "react";
import {
  CheckCircle2,
  FileCheck2,
  FileSearch,
  FileUp,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { Button, StatusItem, useElapsedSeconds } from "@/components/ui";
import { apiClient } from "@/lib/api/tenders/api-client";
import type { AnalyzeUploadResult, OrganizationTier } from "@/types/tenders/api";

interface Props {
  defaultTier?: OrganizationTier;
  onAnalyzed: (result: AnalyzeUploadResult) => Promise<void>;
}

const INSIGHTS = [
  "Key Dates & Closing Deadlines",
  "Turnover & Eligibility Criteria",
  "Required Compliance Documents",
  "EMD & MSME Exemption Checks",
];

const FEATURES = [
  { icon: FileSearch, title: "Extract Key Info", desc: "Pull title, authority, value & dates from the PDF." },
  { icon: ShieldCheck, title: "Check Eligibility", desc: "Compare clauses against your Company Vault." },
  { icon: FileCheck2, title: "Generate Bid Packet", desc: "Build checklists & export PDF or Word forms." },
  { icon: Sparkles, title: "Ask AI", desc: "Get page-cited answers directly from the document." },
];

export function UploadAnalyzeView({ defaultTier = "msme", onAnalyzed }: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [customTitle, setCustomTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadState, setUploadState] = useState<"idle" | "loading" | "success" | "error">("idle");
  const [activeFile, setActiveFile] = useState<{ name: string; sizeLabel: string } | null>(null);
  const [lastDuration, setLastDuration] = useState(0);
  const [err, setErr] = useState("");
  const elapsed = useElapsedSeconds(uploading);

  function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  async function processFile(file: File | null | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && !file.type.includes("pdf")) {
      setErr("Please upload a valid .pdf tender notice, NIT, or RFP document.");
      setUploadState("error");
      return;
    }
    const startedAt = Date.now();
    setActiveFile({ name: file.name, sizeLabel: formatBytes(file.size) });
    setUploading(true);
    setUploadState("loading");
    setErr("");
    try {
      const result = await apiClient.analyzeUploadPdf(file, {
        customTitle: customTitle.trim() || undefined,
        organizationTier: defaultTier,
      });
      setLastDuration((Date.now() - startedAt) / 1000);
      setUploadState("success");
      await onAnalyzed(result);
    } catch (e) {
      setLastDuration((Date.now() - startedAt) / 1000);
      setUploadState("error");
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
      <PageHeader
        icon={<FileUp size={20} />}
        title="Analyze Tender Document"
        subtitle="Drop any government NIT or RFP PDF to extract requirements, eligibility score, and a bid checklist."
      />

      {uploadState === "loading" && (
        <StatusItem
          status="loading"
          label={
            elapsed < 1.8
              ? `Uploading ${activeFile?.name ?? "tender PDF"}...`
              : "Reading clauses & eligibility rules..."
          }
          meta={`${activeFile?.sizeLabel ?? ""}${activeFile?.sizeLabel ? " · " : ""}${elapsed.toFixed(1)}s`}
        />
      )}

      {uploadState === "success" && (
        <StatusItem
          status="success"
          label={`Indexed ${activeFile?.name ?? "tender PDF"} & ready`}
          meta={`${activeFile?.sizeLabel ?? ""}${activeFile?.sizeLabel ? " · " : ""}${lastDuration.toFixed(1)}s`}
        />
      )}

      {uploadState === "error" && err && (
        <StatusItem
          status="error"
          label={err}
          meta={lastDuration > 0 ? `${lastDuration.toFixed(1)}s` : undefined}
        />
      )}

      <div className="split-dashboard">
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
              background: dragging ? "#e8f5f2" : "#f8fafc",
              borderRadius: 16,
              padding: "46px 24px",
              textAlign: "center",
              display: "grid",
              gap: 12,
              justifyItems: "center",
              transition: "all 150ms ease",
            }}
          >
            <div
              style={{
                width: 58,
                height: 58,
                borderRadius: 16,
                background: "#eff6ff",
                color: "#2563eb",
                display: "grid",
                placeItems: "center",
              }}
            >
              <FileUp size={28} />
            </div>
            <div>
              <strong style={{ fontSize: 17, display: "block", color: "#0f172a" }}>
                {uploading ? "Analyzing your tender PDF..." : "Drag & drop your tender PDF here"}
              </strong>
              <span style={{ fontSize: 13, color: "#64748b" }}>
                Supports official NIT, RFP, BoQ &amp; Corrigendum PDFs
              </span>
            </div>

            <input
              ref={inputRef}
              type="file"
              accept="application/pdf,.pdf"
              hidden
              onChange={(e) => {
                void processFile(e.target.files?.[0]);
                e.target.value = "";
              }}
            />

            <Button
              variant="accent"
              size="lg"
              loading={uploading}
              leftIcon={<FileUp size={16} />}
              onClick={() => inputRef.current?.click()}
            >
              {uploading ? "Analyzing PDF..." : "Choose PDF Document"}
            </Button>
          </div>

          <label className="field">
            Optional Custom Title (auto-detected from PDF if left blank)
            <input
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              disabled={uploading}
              placeholder="e.g. Electrical Renovation at Kenilworth Flats"
            />
          </label>
        </div>

        <aside
          className="card"
          style={{
            background: "#eff6ff",
            borderColor: "#cbd5e1",
            display: "grid",
            gap: 14,
            alignSelf: "start",
          }}
        >
          <strong style={{ fontSize: 16, color: "#0f172a" }}>Document Insights</strong>
          <p style={{ margin: 0, fontSize: 13, color: "#475569" }}>
            As soon as you upload a PDF, Tender Intelligence automatically extracts:
          </p>
          <div style={{ display: "grid", gap: 10 }}>
            {INSIGHTS.map((label) => (
              <div
                key={label}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 9,
                  fontSize: 13.5,
                  fontWeight: 500,
                  color: "#0f172a",
                }}
              >
                <CheckCircle2 size={17} color="#2563eb" />
                <span>{label}</span>
              </div>
            ))}
          </div>
        </aside>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 12 }}>
        {FEATURES.map(({ icon: Icon, title, desc }) => (
          <div
            key={title}
            className="card"
            style={{ padding: 16, display: "flex", alignItems: "flex-start", gap: 12 }}
          >
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: 10,
                background: "#eff6ff",
                color: "#2563eb",
                display: "grid",
                placeItems: "center",
                flexShrink: 0,
              }}
            >
              <Icon size={18} />
            </div>
            <div>
              <strong style={{ fontSize: 13.5, color: "#0f172a", display: "block" }}>{title}</strong>
              <span style={{ fontSize: 12.5, color: "#64748b" }}>{desc}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
