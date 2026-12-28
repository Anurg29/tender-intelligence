export const uiColors = {
  navy: "#0f172a",
  teal: "#2563eb",
  tealDark: "#1d4ed8",
  mint: "#60a5fa",
  amber: "#d97706",
  amberBright: "#f59e0b",
  emerald: "#059669",
  blue: "#2563eb",
  indigo: "#4f46e5",
  rose: "#e11d48",
  surface: "#ffffff",
  canvas: "#f8fafc",
  border: "#e2e8f0",
  text: "#0f172a",
  muted: "#64748b",
} as const;

export type AccentTone = "teal" | "emerald" | "blue" | "amber" | "rose" | "slate";

export const tonePalette: Record<
  AccentTone,
  { solid: string; dark: string; softBg: string; border: string; text: string }
> = {
  teal: {
    solid: "#2563eb",
    dark: "#1d4ed8",
    softBg: "#eff6ff",
    border: "#bfdbfe",
    text: "#1d4ed8",
  },
  emerald: {
    solid: "#059669",
    dark: "#047857",
    softBg: "#ecfdf5",
    border: "#a7f3d0",
    text: "#065f46",
  },
  blue: {
    solid: "#2563eb",
    dark: "#1d4ed8",
    softBg: "#eff6ff",
    border: "#bfdbfe",
    text: "#1e40af",
  },
  amber: {
    solid: "#d97706",
    dark: "#b45309",
    softBg: "#fffbeb",
    border: "#fde68a",
    text: "#92400e",
  },
  rose: {
    solid: "#e11d48",
    dark: "#be123c",
    softBg: "#fff1f2",
    border: "#fecdd3",
    text: "#9f1239",
  },
  slate: {
    solid: "#475569",
    dark: "#334155",
    softBg: "#f1f5f9",
    border: "#cbd5e1",
    text: "#334155",
  },
};

export function getCategoryTone(slug: string): AccentTone {
  const s = slug.toLowerCase();
  if (s.includes("electrical")) return "amber";
  if (s.includes("civil")) return "blue";
  if (s.includes("it-")) return "blue";
  if (s.includes("housekeeping")) return "emerald";
  if (s.includes("security")) return "rose";
  return "slate";
}
