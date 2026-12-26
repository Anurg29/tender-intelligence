export function formatInrCompact(amount?: number | null): string {
  if (amount === null || amount === undefined) return "Not specified";
  if (amount >= 10_000_000) {
    return `₹${(amount / 10_000_000).toFixed(2).replace(/\.00$/, "")} Cr`;
  }
  if (amount >= 100_000) {
    return `₹${(amount / 100_000).toFixed(2).replace(/\.00$/, "")} Lakhs`;
  }
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function formatShortDate(iso?: string | null): string {
  if (!iso) return "Open / Pending";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Open / Pending";
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function formatCategoryLabel(slug: string): string {
  return slug
    .split("-")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : ""))
    .join(" & ");
}

export function formatTierLabel(tier?: string | null): string {
  if (tier === "enterprise") return "Large Enterprise";
  if (tier === "partnership") return "Partnership / LLP";
  return "MSME / Citizen";
}
