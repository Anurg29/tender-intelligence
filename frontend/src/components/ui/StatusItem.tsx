"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Spinner } from "./Spinner";

export type StatusItemState = "loading" | "success" | "error";

export interface StatusItemProps {
  status: StatusItemState;
  label: string;
  meta?: string;
  className?: string;
}

export function useElapsedSeconds(active: boolean): number {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!active) return;
    setElapsed(0);
    const startedAt = Date.now();
    const id = window.setInterval(() => {
      setElapsed((Date.now() - startedAt) / 1000);
    }, 100);
    return () => window.clearInterval(id);
  }, [active]);

  return elapsed;
}

export function StatusItem({ status, label, meta, className = "" }: StatusItemProps) {
  const palette =
    status === "success"
      ? { bg: "#eef7f5", border: "#b5ddd4", text: "#084c42", meta: "#08695c" }
      : status === "error"
        ? { bg: "#fef2f2", border: "#fecaca", text: "#991b1b", meta: "#b91c1c" }
        : { bg: "#f4f7f7", border: "#dce6e4", text: "#08242b", meta: "#334155" };

  return (
    <div
      role="status"
      aria-live="polite"
      className={className}
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 14,
        padding: "10px 16px",
        borderRadius: 14,
        background: palette.bg,
        border: `1px solid ${palette.border}`,
        transition: "background-color 180ms ease, border-color 180ms ease",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0, flex: 1 }}>
        <span
          style={{
            width: 18,
            height: 18,
            display: "grid",
            placeItems: "center",
            flexShrink: 0,
          }}
        >
          {status === "loading" && <Spinner scale={0.44} color="#08695c" label={label} />}
          {status === "success" && <CheckCircle2 size={16} color="#0a6e62" />}
          {status === "error" && <AlertCircle size={16} color="#b91c1c" />}
        </span>
        <span
          style={{
            fontSize: 13.5,
            fontWeight: 500,
            color: palette.text,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
        >
          {label}
        </span>
      </div>

      {meta && (
        <span
          className="mono"
          style={{
            fontSize: 12.5,
            fontWeight: 600,
            color: palette.meta,
            fontVariantNumeric: "tabular-nums",
            whiteSpace: "nowrap",
            flexShrink: 0,
          }}
        >
          {meta}
        </span>
      )}
    </div>
  );
}
