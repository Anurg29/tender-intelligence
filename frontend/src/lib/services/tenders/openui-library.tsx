"use client";

import { createLibrary, defineComponent } from "@openuidev/react-lang";
import { BookOpenCheck, Lock, Scale } from "lucide-react";
import { z } from "zod";
import type { RagCitation, RagQueryResponse } from "@/types/tenders/api";

export const AnswerCardComponent = defineComponent({
  name: "AnswerCard",
  description: "Displays the grounded AI answer, retrieval mode badge, and key takeaways.",
  props: z.object({
    answer: z.string(),
    status: z.enum(["answered", "insufficient_evidence"]),
    retrievalMode: z.enum(["cag", "rag", "hybrid"]).optional(),
    citationCount: z.number(),
    summaryPoints: z.array(z.string()).default([]),
    orgName: z.string().default("your workspace"),
  }),
  component: ({ props }) => (
    <div className="card" style={{ background: "#eef7f5", borderColor: "#a7dcd0" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
          flexWrap: "wrap",
          marginBottom: 12,
        }}
      >
        <strong style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 16, color: "#08242b" }}>
          <BookOpenCheck size={18} color="#0a6e62" /> Answer
        </strong>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {props.retrievalMode && (
            <span className="pill pill-blue mono">{props.retrievalMode.toUpperCase()}</span>
          )}
          <span
            className={`pill ${props.status === "answered" ? "pill-emerald" : "pill-amber"}`}
          >
            {props.status === "answered"
              ? `Verified from ${props.citationCount} source(s)`
              : "More PDF evidence needed"}
          </span>
        </div>
      </div>

      <p style={{ margin: "0 0 12px", lineHeight: 1.65, fontSize: 14.5, color: "#0b252c" }}>
        {props.answer}
      </p>

      {props.summaryPoints.length > 0 && (
        <div
          style={{
            background: "rgba(255,255,255,0.84)",
            borderRadius: 10,
            padding: 12,
            border: "1px solid #cce6df",
          }}
        >
          <strong style={{ fontSize: 12, color: "#08695c", display: "block", marginBottom: 6 }}>
            KEY TAKEAWAYS
          </strong>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: "grid", gap: 4 }}>
            {props.summaryPoints.map((pt, i) => (
              <li key={i}>{pt}</li>
            ))}
          </ul>
        </div>
      )}

      <div
        style={{
          marginTop: 12,
          display: "flex",
          alignItems: "center",
          gap: 6,
          fontSize: 12,
          color: "#4b6369",
        }}
      >
        <Lock size={13} color="#0a6e62" />
        Strict organization-only access ({props.orgName}) — data never leaks across workspaces.
      </div>
    </div>
  ),
});

export const TenderSummaryTableComponent = defineComponent({
  name: "TenderSummaryTable",
  description: "Renders a compact comparison table for Tender Record citations returned by CAG.",
  props: z.object({
    rows: z.array(
      z.object({
        reference: z.string(),
        title: z.string(),
        summary: z.string(),
      }),
    ),
  }),
  component: ({ props }) =>
    props.rows.length === 0 ? null : (
      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ padding: "12px 16px", borderBottom: "1px solid #dce7e5", fontWeight: 700, fontSize: 14, color: "#08242b" }}>
          Matched Tenders ({props.rows.length})
        </div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ background: "#f4f9f8", textAlign: "left", color: "#4b6369" }}>
                <th style={{ padding: "10px 14px", borderBottom: "1px solid #dce7e5" }}>Reference</th>
                <th style={{ padding: "10px 14px", borderBottom: "1px solid #dce7e5" }}>Title</th>
                <th style={{ padding: "10px 14px", borderBottom: "1px solid #dce7e5" }}>Key Details</th>
              </tr>
            </thead>
            <tbody>
              {props.rows.map((r, i) => (
                <tr key={i} style={{ borderBottom: "1px solid #ebf1f0" }}>
                  <td className="mono" style={{ padding: "10px 14px", fontSize: 12, color: "#08695c", whiteSpace: "nowrap" }}>
                    {r.reference}
                  </td>
                  <td style={{ padding: "10px 14px", fontWeight: 600, color: "#08242b" }}>{r.title}</td>
                  <td style={{ padding: "10px 14px", color: "#475569" }}>{r.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    ),
});

export const RuleNoticeComponent = defineComponent({
  name: "RuleNotice",
  description: "Displays applicable statutory Indian procurement rules.",
  props: z.object({
    ruleCode: z.string(),
    title: z.string(),
    explanation: z.string(),
  }),
  component: ({ props }) => (
    <div
      style={{
        padding: 12,
        borderRadius: 10,
        background: "#f4f9f8",
        border: "1px solid #d5e6e2",
      }}
    >
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
        <Scale size={14} color="#08695c" />
        <span className="pill pill-blue mono">{props.ruleCode}</span>
        <strong style={{ fontSize: 13 }}>{props.title}</strong>
      </div>
      <p style={{ margin: 0, fontSize: 12.5, color: "#334155", lineHeight: 1.5 }}>
        {props.explanation}
      </p>
    </div>
  ),
});

export const CitationCardComponent = defineComponent({
  name: "CitationCard",
  description: "Displays a color-coded verified source card (PDF Page, Tender Record, or Company Vault).",
  props: z.object({
    sourceType: z.enum(["document", "tender_record", "org_profile"]).default("document"),
    pageNumber: z.number(),
    referenceNumber: z.string().nullable().optional(),
    title: z.string().nullable().optional(),
    sectionPath: z.string().nullable().optional(),
    quote: z.string(),
  }),
  component: ({ props }) => {
    const isVault = props.sourceType === "org_profile";
    const isRecord = props.sourceType === "tender_record";
    const badgeClass = isRecord ? "pill-blue" : "pill-emerald";
    const badgeLabel = isVault
      ? "Your Company Vault"
      : isRecord
        ? `Tender Record${props.referenceNumber ? ` · ${props.referenceNumber}` : ""}`
        : `PDF Page ${props.pageNumber}`;
    return (
      <div
        style={{
          padding: 12,
          borderRadius: 10,
          background: "#f6faf9",
          border: "1px solid #dce7e5",
        }}
      >
        <span className={`pill ${badgeClass}`} style={{ marginBottom: 6, display: "inline-flex" }}>
          {badgeLabel}
        </span>
        {props.sectionPath && !isVault && !isRecord && (
          <div style={{ fontSize: 12, fontWeight: 600, color: "#08242b", marginBottom: 4 }}>
            {props.sectionPath}
          </div>
        )}
        {isRecord && props.title && (
          <div style={{ fontSize: 12, fontWeight: 600, color: "#08242b", marginBottom: 4 }}>
            {props.title}
          </div>
        )}
        <p style={{ margin: 0, fontSize: 12.5, color: "#475569", lineHeight: 1.5 }}>{props.quote}</p>
      </div>
    );
  },
});

export const tenderOpenUiLibrary = createLibrary({
  components: [
    AnswerCardComponent,
    TenderSummaryTableComponent,
    RuleNoticeComponent,
    CitationCardComponent,
  ],
  root: "AnswerCard",
});

export function extractTenderTableRows(citations: RagCitation[]) {
  return citations
    .filter((c) => c.source_type === "tender_record")
    .map((c) => ({
      reference: c.reference_number || "N/A",
      title: c.title || "Tender",
      summary: c.quote.slice(0, 140),
    }));
}

export type OpenUiRagResponse = RagQueryResponse;
