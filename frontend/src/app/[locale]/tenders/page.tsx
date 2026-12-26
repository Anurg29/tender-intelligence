"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DashboardView } from "@/components/modules/tenders/bidder/DashboardView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";
import { apiClient } from "@/lib/api/tenders/api-client";
import type { BidPacket, TenderEligibility } from "@/types/tenders/api";

export default function TendersDashboardPage() {
  const params = useParams<{ locale?: string }>();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const base = `/${locale}/tenders`;

  const { user, org, summary, tenders, suggestions, selectedTender, setSelectedTender } =
    useTendersContext();
  const [eligibility, setEligibility] = useState<TenderEligibility | null>(null);
  const [bidPacket, setBidPacket] = useState<BidPacket | null>(null);

  const active = selectedTender ?? suggestions[0]?.tender ?? tenders[0] ?? null;

  useEffect(() => {
    if (!active) return;
    let alive = true;
    void Promise.all([
      apiClient.getEligibility(active.id).catch(() => null),
      apiClient.getBid(active.id).catch(() => null),
    ]).then(([el, pkt]) => {
      if (!alive) return;
      setEligibility(el);
      setBidPacket(pkt);
    });
    return () => {
      alive = false;
    };
  }, [active?.id]);

  return (
    <DashboardView
      userName={user?.full_name ?? "there"}
      org={org}
      summary={summary}
      tenders={tenders}
      suggestions={suggestions}
      selectedTender={active}
      eligibility={eligibility}
      bidPacket={bidPacket}
      onSelectTender={setSelectedTender}
      onOpenTenderDetail={(t, tab) => {
        setSelectedTender(t);
        router.push(`${base}/${t.id}${tab ? `?tab=${tab}` : ""}`);
      }}
      onNavigate={(view) => {
        const map: Record<string, string> = {
          tenders: `${base}/browse`,
          upload: `${base}/upload`,
          "ask-ai": `${base}/ask-ai`,
          "bid-builder": `${base}/bid-builder`,
          settings: `${base}/vault`,
        };
        router.push(map[view] ?? base);
      }}
    />
  );
}
