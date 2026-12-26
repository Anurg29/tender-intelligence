import type { ReactNode } from "react";
import { tonePalette, type AccentTone } from "./tokens";

export interface StatCardProps {
  label: string;
  value: string | number;
  icon: ReactNode;
  tone?: AccentTone;
  subtitle?: string;
  onClick?: () => void;
}

export function StatCard({
  label,
  value,
  icon,
  tone = "teal",
  subtitle,
  onClick,
}: StatCardProps) {
  const p = tonePalette[tone];
  const Tag = onClick ? "button" : "div";

  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 14,
        width: "100%",
        textAlign: "left",
        padding: 16,
        borderRadius: 14,
        border: "1px solid #dce7e5",
        borderTop: `3px solid ${p.solid}`,
        background: `linear-gradient(180deg, ${p.softBg} 0%, #ffffff 50%)`,
        boxShadow: "0 1px 3px rgba(8,36,43,0.04)",
        cursor: onClick ? "pointer" : "default",
      }}
    >
      <div
        style={{
          width: 42,
          height: 42,
          borderRadius: 12,
          background: p.solid,
          color: "#ffffff",
          display: "grid",
          placeItems: "center",
          flexShrink: 0,
          boxShadow: `0 4px 10px ${p.border}`,
        }}
      >
        {icon}
      </div>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 12, fontWeight: 600, color: p.text }}>{label}</div>
        <strong style={{ fontSize: 24, color: p.dark, display: "block", lineHeight: 1.2 }}>
          {value}
        </strong>
        {subtitle && (
          <span style={{ fontSize: 11.5, color: "#5c7076" }}>{subtitle}</span>
        )}
      </div>
    </Tag>
  );
}
