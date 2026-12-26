"use client";

import { useParams, useRouter } from "next/navigation";
import { AlertsView } from "@/components/modules/tenders/bidder/AnalyticsAlertsView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

export default function AlertsPage() {
  const params = useParams<{ locale?: string }>();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const { alerts } = useTendersContext();

  return (
    <AlertsView
      alerts={alerts}
      onOpenTenderId={(tid) => router.push(`/${locale}/tenders/${tid}`)}
    />
  );
}
