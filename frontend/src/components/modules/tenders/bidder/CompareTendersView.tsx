"use client";

import { useMemo, useState } from "react";
import { ArrowRight, CheckCircle2, Columns2, Scale, SlidersHorizontal, Sparkles } from "lucide-react";
import { AiButton, Button, CompareSlider } from "@/components/ui";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { formatCategoryLabel, formatInrCompact, formatShortDate } from "@/lib/services/tenders/formatters";
import type { Tender } from "@/types/tenders/api";

interface Props {
  tenders: Tender[];
  initialA?: string;
  initialB?: string;
  onOpenDetail: (tender: Tender) => void;
  onAskAi: (tender: Tender) => void;
}

function TenderSliderCard({ tender, dark }: { tender: Tender; dark?: boolean }) {
  const muted = dark ? "#b5cbd0" : "#5c7076";
  const labelColor = dark ? "#7ec9b8" : "#08695c";
  const tileBg = dark ? "rgba(255,255,255,0.08)" : "#f4f9f8";
  const tileBorder = dark ? "rgba(255,255,255,0.14)" : "#dce7e5";

  return (
    <div style={{ padding: "26px 32px", display: "grid", gap: 18 }}>
      <div>
        <span
          className="mono"
          style={{
            display: "inline-block",
            fontSize: 11.5,
            fontWeight: 700,
            color: labelColor,
            textTransform: "uppercase",
            letterSpacing: "0.05em",
          }}
        >
          {tender.portal_slug} · {tender.reference_number}
        </span>
        <h3 style={{ margin: "6px 0 4px", fontSize: 20, lineHeight: 1.3 }}>
          {tender.title}
        </h3>
        <p style={{ margin: 0, fontSize: 13, color: muted }}>
          {tender.issuing_authority || "Government Authority"}
        </p>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 }}>
        {[
          { label: "Estimated Value", val: tender.estimated_value_inr != null ? formatInrCompact(tender.estimated_value_inr) : "Not specified" },
          { label: "EMD Amount", val: tender.emd_amount_inr != null ? formatInrCompact(tender.emd_amount_inr) : "Not specified" },
          { label: "Due Date", val: formatShortDate(tender.deadline_at) },
          { label: "MSME Exemption", val: tender.is_msme_exempt ? "Exempt" : "Standard / Verify" },
          { label: "Sector", val: formatCategoryLabel(tender.category) },
          { label: "State / Region", val: tender.location_state || "India" },
        ].map((item) => (
          <div
            key={item.label}
            style={{
              padding: "12px 14px",
              borderRadius: 12,
              background: tileBg,
              border: `1px solid ${tileBorder}`,
            }}
          >
            <div style={{ fontSize: 11.5, color: muted, fontWeight: 600 }}>{item.label}</div>
            <strong className="mono" style={{ display: "block", marginTop: 4, fontSize: 14 }}>
              {item.val}
            </strong>
          </div>
        ))}
      </div>
    </div>
  );
}

export function CompareTendersView({
  tenders,
  initialA,
  initialB,
  onOpenDetail,
  onAskAi,
}: Props) {
  const [tenderAId, setTenderAId] = useState(initialA || tenders[0]?.id || "");
  const [tenderBId, setTenderBId] = useState(initialB || tenders[1]?.id || tenders[0]?.id || "");
  const [viewMode, setViewMode] = useState<"matrix" | "slider">("matrix");

  const tenderA = useMemo(
    () => tenders.find((t) => t.id === tenderAId) ?? tenders[0] ?? null,
    [tenders, tenderAId],
  );
  const tenderB = useMemo(
    () => tenders.find((t) => t.id === tenderBId) ?? tenders[1] ?? tenders[0] ?? null,
    [tenders, tenderBId],
  );

  if (tenders.length < 2 || !tenderA || !tenderB) {
    return (
      <div style={{ display: "grid", gap: 16 }}>
        <PageHeader
          icon={<Scale size={20} />}
          title="Compare Tenders"
          subtitle="Pick any two tenders to compare value, EMD, deadline, and eligibility side-by-side."
        />
        <div className="card" style={{ padding: 32, textAlign: "center", color: "#5c7076" }}>
          Upload or import at least 2 tenders to start comparing them.
        </div>
      </div>
    );
  }

  const lowerEmd =
    tenderA.emd_amount_inr != null && tenderB.emd_amount_inr != null
      ? tenderA.emd_amount_inr < tenderB.emd_amount_inr
        ? "a"
        : tenderB.emd_amount_inr < tenderA.emd_amount_inr
          ? "b"
          : null
      : null;

  const laterDeadline =
    tenderA.deadline_at && tenderB.deadline_at
      ? new Date(tenderA.deadline_at).getTime() > new Date(tenderB.deadline_at).getTime()
        ? "a"
        : new Date(tenderB.deadline_at).getTime() > new Date(tenderA.deadline_at).getTime()
          ? "b"
          : null
      : null;

  const rows: Array<{
    label: string;
    a: string;
    b: string;
    win?: "a" | "b" | null;
    winNote?: string;
    mono?: boolean;
  }> = [
    { label: "Authority", a: tenderA.issuing_authority || "—", b: tenderB.issuing_authority || "—" },
    { label: "Reference No", a: tenderA.reference_number, b: tenderB.reference_number, mono: true },
    { label: "Portal", a: tenderA.portal_slug.toUpperCase(), b: tenderB.portal_slug.toUpperCase(), mono: true },
    { label: "Sector", a: formatCategoryLabel(tenderA.category), b: formatCategoryLabel(tenderB.category) },
    { label: "Status", a: tenderA.status.toUpperCase(), b: tenderB.status.toUpperCase() },
    {
      label: "Estimated Value",
      a: tenderA.estimated_value_inr != null ? formatInrCompact(tenderA.estimated_value_inr) : "—",
      b: tenderB.estimated_value_inr != null ? formatInrCompact(tenderB.estimated_value_inr) : "—",
      mono: true,
    },
    {
      label: "EMD Amount",
      a: tenderA.emd_amount_inr != null ? formatInrCompact(tenderA.emd_amount_inr) : "—",
      b: tenderB.emd_amount_inr != null ? formatInrCompact(tenderB.emd_amount_inr) : "—",
      win: lowerEmd,
      winNote: "Lower EMD",
      mono: true,
    },
    {
      label: "MSME Exemption",
      a: tenderA.is_msme_exempt ? "Exempt" : "Not marked",
      b: tenderB.is_msme_exempt ? "Exempt" : "Not marked",
      win:
        tenderA.is_msme_exempt && !tenderB.is_msme_exempt
          ? "a"
          : !tenderA.is_msme_exempt && tenderB.is_msme_exempt
            ? "b"
            : null,
      winNote: "MSME Friendly",
    },
    {
      label: "Due Date",
      a: formatShortDate(tenderA.deadline_at),
      b: formatShortDate(tenderB.deadline_at),
      win: laterDeadline,
      winNote: "More Time",
      mono: true,
    },
    { label: "State / Region", a: tenderA.location_state || "—", b: tenderB.location_state || "—" },
  ];

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader
        icon={<Scale size={20} />}
        title="Compare Two Tenders"
        subtitle="Evaluate estimated value, EMD, MSME exemptions, and due dates using Side-by-Side or the interactive Compare Slider."
        actions={
          <div className="status-tabs">
            <button
              type="button"
              className={`status-tab ${viewMode === "matrix" ? "active" : ""}`}
              onClick={() => setViewMode("matrix")}
              style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
            >
              <Columns2 size={14} /> Side-by-Side
            </button>
            <button
              type="button"
              className={`status-tab ${viewMode === "slider" ? "active" : ""}`}
              onClick={() => setViewMode("slider")}
              style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
            >
              <SlidersHorizontal size={14} /> Compare Slider
            </button>
          </div>
        }
      />

      <section
        className="card"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: 14,
          alignItems: "end",
        }}
      >
        <label className="field">
          Tender A (Left)
          <select value={tenderA.id} onChange={(e) => setTenderAId(e.target.value)}>
            {tenders.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.reference_number})
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          Tender B (Right)
          <select value={tenderB.id} onChange={(e) => setTenderBId(e.target.value)}>
            {tenders.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.reference_number})
              </option>
            ))}
          </select>
        </label>
      </section>

      {viewMode === "slider" ? (
        <CompareSlider
          firstLabel={`A: ${tenderA.reference_number}`}
          secondLabel={`B: ${tenderB.reference_number}`}
          first={<TenderSliderCard tender={tenderA} />}
          second={<TenderSliderCard tender={tenderB} dark />}
          minHeight={380}
        />
      ) : (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", minWidth: 680 }}>
              <thead>
                <tr style={{ background: "#f4f8f7", borderBottom: "1px solid #dfece9" }}>
                  <th style={{ textAlign: "left", padding: "12px 16px", fontSize: 12, color: "#4b6369", width: 170 }}>
                    Metric
                  </th>
                  <th style={{ textAlign: "left", padding: "12px 16px", fontSize: 13.5, color: "#08242b" }}>
                    <span className="pill pill-emerald" style={{ marginRight: 8 }}>A</span>
                    {tenderA.title}
                  </th>
                  <th style={{ textAlign: "left", padding: "12px 16px", fontSize: 13.5, color: "#08242b" }}>
                    <span className="pill pill-blue" style={{ marginRight: 8 }}>B</span>
                    {tenderB.title}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.label} style={{ borderBottom: "1px solid #ebf1f0" }}>
                    <td style={{ padding: "12px 16px", fontSize: 12.5, fontWeight: 700, color: "#4b6369" }}>
                      {row.label}
                    </td>
                    <td style={{ padding: "12px 16px", fontSize: 13.5, background: row.win === "a" ? "#f2fbf8" : "transparent" }}>
                      <span className={row.mono ? "mono" : undefined} style={{ fontWeight: row.win === "a" ? 700 : 500 }}>
                        {row.a}
                      </span>
                      {row.win === "a" && row.winNote && (
                        <span className="pill pill-emerald" style={{ marginLeft: 8, display: "inline-flex", alignItems: "center", gap: 3 }}>
                          <CheckCircle2 size={11} /> {row.winNote}
                        </span>
                      )}
                    </td>
                    <td style={{ padding: "12px 16px", fontSize: 13.5, background: row.win === "b" ? "#f2fbf8" : "transparent" }}>
                      <span className={row.mono ? "mono" : undefined} style={{ fontWeight: row.win === "b" ? 700 : 500 }}>
                        {row.b}
                      </span>
                      {row.win === "b" && row.winNote && (
                        <span className="pill pill-emerald" style={{ marginLeft: 8, display: "inline-flex", alignItems: "center", gap: 3 }}>
                          <CheckCircle2 size={11} /> {row.winNote}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div
            style={{
              padding: "14px 16px",
              borderTop: "1px solid #ebf1f0",
              display: "flex",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <Button variant="secondary" size="sm" rightIcon={<ArrowRight size={14} />} onClick={() => onOpenDetail(tenderA)}>
                Open Tender A
              </Button>
              <Button variant="secondary" size="sm" rightIcon={<ArrowRight size={14} />} onClick={() => onOpenDetail(tenderB)}>
                Open Tender B
              </Button>
            </div>
            <AiButton size="sm" onClick={() => onAskAi(tenderA)}>
              <Sparkles size={13} /> Ask AI About Selection
            </AiButton>
          </div>
        </div>
      )}
    </div>
  );
}
