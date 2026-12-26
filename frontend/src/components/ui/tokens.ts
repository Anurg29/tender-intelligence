export const uiColors = {
  navy: "#08242b",
  teal: "#0a6e62",
  tealDark: "#065348",
  mint: "#5ec7b2",
  amber: "#d97706",
  amberBright: "#f59e0b",
  emerald: "#059669",
  blue: "#0284c7",
  indigo: "#6366f1",
  rose: "#e11d48",
  surface: "#ffffff",
  canvas: "#f4f8f7",
  border: "#dce7e5",
  text: "#0b252c",
  muted: "#5c7076",
} as const;

export type AccentTone = "teal" | "emerald" | "blue" | "amber" | "rose" | "slate";

export const tonePalette: Record<
  AccentTone,
  { solid: string; dark: string; softBg: string; border: string; text: string }
> = {
  teal: {
    solid: "#0a6e62",
    dark: "#065348",
    softBg: "#eef7f5",
    border: "#99f6e4",
    text: "#065f46",
  },
  emerald: {
    solid: "#059669",
    dark: "#047857",
    softBg: "#ecfdf5",
    border: "#a7f3d0",
    text: "#065f46",
  },
  blue: {
    solid: "#0284c7",
    dark: "#0369a1",
    softBg: "#f0f9ff",
    border: "#bae6fd",
    text: "#0c4a6e",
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
  return "teal";
}
