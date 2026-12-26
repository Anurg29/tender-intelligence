import type { HTMLAttributes, ReactNode } from "react";
import { tonePalette, type AccentTone } from "./tokens";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  accent?: AccentTone;
  accentSide?: "top" | "left";
  tinted?: boolean;
  padding?: number | string;
  children: ReactNode;
}

export function Card({
  accent,
  accentSide = "left",
  tinted = false,
  padding = 18,
  style,
  children,
  ...rest
}: CardProps) {
  const p = accent ? tonePalette[accent] : null;
  return (
    <div
      style={{
        background:
          p && tinted ? `linear-gradient(180deg, ${p.softBg} 0%, #ffffff 55%)` : "#ffffff",
        border: "1px solid #dce7e5",
        borderRadius: 14,
        padding,
        boxShadow: "0 1px 3px rgba(8,36,43,0.04)",
        ...(p && accentSide === "top" ? { borderTop: `3px solid ${p.solid}` } : {}),
        ...(p && accentSide === "left" ? { borderLeft: `4px solid ${p.solid}` } : {}),
        ...style,
      }}
      {...rest}
    >
      {children}
    </div>
  );
}
