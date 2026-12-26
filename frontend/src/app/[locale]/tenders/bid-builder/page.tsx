"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FileCheck2 } from "lucide-react";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { TenderDetailView } from "@/components/modules/tenders/bidder/TenderDetailView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

export default function BidBuilderPage() {
  const params = useParams<{ locale?: string }>();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const base = `/${locale}/tenders`;
  const { org, selectedTender, latestAnalysis, tenders } = useTendersContext();
  const active = selectedTender ?? tenders[0] ?? null;

  if (!active) {
    return (
      <div style={{ display: "grid", gap: 16 }}>
        <PageHeader
          icon={<FileCheck2 size={20} />}
          title="Bid Packet Builder"
          subtitle="Select a tender first to generate its compliance checklist and export PDF/DOCX."
        />
        <div className="card">
          <p style={{ margin: "0 0 12px", color: "#5c7076" }}>
            No tender selected yet. Browse tenders or upload a tender PDF to get started.
          </p>
          <Link href={`${base}/browse`} className="btn btn-primary">
            Browse Tenders →
          </Link>
        </div>
      </div>
    );
  }

  return (
    <TenderDetailView
      tender={active}
      org={org}
      initialTab="requirements"
      initialAnalysis={latestAnalysis}
      onBack={() => window.history.back()}
      onOpenVault={() => {
        window.location.href = `${base}/vault`;
      }}
    />
  );
}
