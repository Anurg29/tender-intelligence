"use client";

import { useParams, useRouter } from "next/navigation";
import { UploadAnalyzeView } from "@/components/modules/tenders/bidder/UploadAnalyzeView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

export default function UploadTenderPage() {
  const params = useParams<{ locale?: string }>();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const { org, setLatestAnalysis, setSelectedTender, setTenders, refresh } = useTendersContext();

  return (
    <UploadAnalyzeView
      defaultTier={org?.organization_tier}
      onAnalyzed={async (result) => {
        setLatestAnalysis(result);
        setSelectedTender(result.tender);
        setTenders([result.tender]);
        await refresh();
        router.push(`/${locale}/tenders/${result.tender.id}?tab=requirements`);
      }}
    />
  );
}
