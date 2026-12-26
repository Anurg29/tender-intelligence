import type { Organization } from "@/types/tenders/api";

export interface VaultCompleteness {
  score: number;
  completedCount: number;
  totalCount: number;
  isComplete: boolean;
  missingFields: string[];
}

export function computeVaultCompleteness(org: Organization | null): VaultCompleteness {
  if (!org) {
    return {
      score: 0,
      completedCount: 0,
      totalCount: 9,
      isComplete: false,
      missingFields: ["Organization details"],
    };
  }

  const checks: Array<[string, boolean]> = [
    ["Organization Name", Boolean(org.name?.trim())],
    ["GST Number", Boolean(org.gst_number?.trim())],
    ["PAN Number", Boolean(org.pan_number?.trim())],
    ["Annual Turnover", Boolean(org.annual_turnover_inr && org.annual_turnover_inr > 0)],
    ["Max Affordable EMD", Boolean(org.max_emd_inr && org.max_emd_inr > 0)],
    ["Business Sectors", (org.business_categories?.length ?? 0) > 0],
    ["Preferred States", (org.preferred_states?.length ?? 0) > 0],
    ["Certifications", (org.certifications?.length ?? 0) > 0],
    ["Past Projects", (org.past_projects?.length ?? 0) > 0],
  ];

  const completedCount = checks.filter(([, ok]) => ok).length;
  const totalCount = checks.length;
  const missingFields = checks.filter(([, ok]) => !ok).map(([label]) => label);
  const score = Math.round((completedCount / totalCount) * 100);

  return {
    score,
    completedCount,
    totalCount,
    isComplete: completedCount >= 7,
    missingFields,
  };
}
