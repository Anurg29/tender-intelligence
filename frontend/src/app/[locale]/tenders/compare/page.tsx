"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { CompareTendersView } from "@/components/modules/tenders/bidder/CompareTendersView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

function CompareInner() {
  const params = useParams<{ locale?: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const base = `/${locale}/tenders`;
  const { tenders, setSelectedTender } = useTendersContext();

  return (
    <CompareTendersView
      tenders={tenders}
      initialA={searchParams.get("a") ?? undefined}
      initialB={searchParams.get("b") ?? undefined}
      onOpenDetail={(t) => {
        setSelectedTender(t);
        router.push(`${base}/${t.id}`);
      }}
      onAskAi={(t) => {
        setSelectedTender(t);
        router.push(`${base}/ask-ai`);
      }}
    />
  );
}

export default function CompareTendersPage() {
  return (
    <Suspense fallback={null}>
      <CompareInner />
    </Suspense>
  );
}
