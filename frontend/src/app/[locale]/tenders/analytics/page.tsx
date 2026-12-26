"use client";

import { AnalyticsView } from "@/components/modules/tenders/bidder/AnalyticsAlertsView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";

export default function AnalyticsPage() {
  const { summary } = useTendersContext();
  return <AnalyticsView summary={summary} />;
}
