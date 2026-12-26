"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { TenderDetailView } from "@/components/modules/tenders/bidder/TenderDetailView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";
import { apiClient } from "@/lib/api/tenders/api-client";
import type { Tender } from "@/types/tenders/api";

export default function TenderDetailPage() {
  const params = useParams<{ locale?: string; id?: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const tenderId = params?.id ?? "";
  const base = `/${locale}/tenders`;

  const { org, tenders, selectedTender, latestAnalysis, setSelectedTender } = useTendersContext();
  const initialTab = searchParams.get("tab") ?? "overview";

  const [tender, setTender] = useState<Tender | null>(
    () => selectedTender?.id === tenderId ? selectedTender : tenders.find((t) => t.id === tenderId) ?? null,
  );
  const [loading, setLoading] = useState(!tender);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!tenderId || tender?.id === tenderId) return;
    let alive = true;
    setLoading(true);
    apiClient
      .getTender(tenderId)
      .then((t) => {
        if (!alive) return;
        setTender(t);
        setSelectedTender(t);
      })
      .catch((e) => {
        if (alive) setErr(e instanceof Error ? e.message : "Tender not found");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [tenderId, tender?.id, setSelectedTender]);

  if (loading) {
    return <div className="card">Loading tender details...</div>;
  }

  if (!tender || err) {
    return (
      <div className="card">
        <p style={{ color: "#991b1b" }}>{err || "Tender not found."}</p>
        <button className="btn btn-secondary" type="button" onClick={() => router.push(`${base}/browse`)}>
          ← Back to Browse Tenders
        </button>
      </div>
    );
  }

  return (
    <TenderDetailView
      tender={tender}
      org={org}
      initialTab={initialTab}
      initialAnalysis={latestAnalysis}
      onBack={() => router.push(`${base}/browse`)}
      onOpenVault={() => router.push(`${base}/vault`)}
    />
  );
}
