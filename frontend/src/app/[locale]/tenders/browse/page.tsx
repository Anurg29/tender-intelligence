import { BrowseTendersClient } from "@/components/modules/tenders/bidder/BrowseTendersClient";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

export default async function BrowseTendersPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const safeLocale = isValidLocale(locale) ? locale : DEFAULT_LOCALE;
  return <BrowseTendersClient locale={safeLocale} />;
}
