"use client";

import { Activity } from "lucide-react";
import { formatInrCompact, formatShortDate } from "@/lib/services/tenders/formatters";
import type { Tender } from "@/types/tenders/api";

export interface TenderTickerProps {
  tenders: Tender[];
  onSelect?: (tender: Tender) => void;
}

export function TenderTicker({ tenders, onSelect }: TenderTickerProps) {
  const openTenders = tenders.filter((t) => t.status === "open").slice(0, 12);
  if (openTenders.length === 0) return null;

  const items = [...openTenders, ...openTenders];

  return (
    <div
      className="ti-ticker-wrap"
      aria-label="Live open tenders ticker"
      style={{
        display: "flex",
        alignItems: "center",
        background: "#ffffff",
        border: "1px solid #e2e8f0",
        borderRadius: 12,
        overflow: "hidden",
        height: 42,
      }}
    >
      <div
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          padding: "0 14px",
          height: "100%",
          background: "#0f172a",
          color: "#60a5fa",
          fontSize: 11.5,
          fontWeight: 700,
          letterSpacing: "0.04em",
          textTransform: "uppercase",
          whiteSpace: "nowrap",
          flexShrink: 0,
        }}
      >
        <Activity size={13} />
        Open Feed
      </div>

      <div style={{ overflow: "hidden", flex: 1 }}>
        <div className="ti-ticker-track">
          {items.map((t, idx) => (
            <button
              key={`${t.id}-${idx}`}
              type="button"
              onClick={() => onSelect?.(t)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                border: 0,
                background: "transparent",
                padding: "0 18px",
                borderRight: "1px solid #f1f5f9",
                cursor: onSelect ? "pointer" : "default",
                whiteSpace: "nowrap",
                fontSize: 12.5,
                color: "#0f172a",
              }}
            >
              <span
                className="mono"
                style={{ fontSize: 11, fontWeight: 700, color: "#2563eb" }}
              >
                {t.portal_slug.toUpperCase()}
              </span>
              <span
                style={{
                  maxWidth: 230,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  fontWeight: 600,
                }}
              >
                {t.title}
              </span>
              {t.estimated_value_inr != null && (
                <span className="mono" style={{ fontSize: 11.5, color: "#047857", fontWeight: 700 }}>
                  {formatInrCompact(t.estimated_value_inr)}
                </span>
              )}
              {t.deadline_at && (
                <span className="mono" style={{ fontSize: 11, color: "#64748b" }}>
                  Due {formatShortDate(t.deadline_at)}
                </span>
              )}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
