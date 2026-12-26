"use client";

import { CompanyVaultView } from "@/components/modules/tenders/bidder/CompanyVaultView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";

export default function VaultPage() {
  const { user, org, categories, websites, refresh, setUser, setOrg } = useTendersContext();

  if (!user || !org) return null;

  return (
    <CompanyVaultView
      user={user}
      org={org}
      categories={categories}
      websites={websites}
      onRefreshWebsites={refresh}
      onUserSaved={setUser}
      onOrgSaved={setOrg}
    />
  );
}
