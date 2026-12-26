import type { ReactNode } from "react";
import { tonePalette, type AccentTone } from "./tokens";

export interface BadgeProps {
  tone?: AccentTone;
  children: ReactNode;
  className?: string;
}

export function Badge({ tone = "slate", children, className = "" }: BadgeProps) {
  const p = tonePalette[tone];
  return (
    <span
      className={className}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 4,
        fontSize: 11.5,
        fontWeight: 700,
        padding: "3px 9px",
        borderRadius: 999,
        background: p.softBg,
        color: p.text,
        border: `1px solid ${p.border}`,
        lineHeight: 1.4,
        whiteSpace: "nowrap",
      }}
    >
      {children}
    </span>
  );
}
