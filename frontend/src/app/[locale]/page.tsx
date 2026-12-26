import { LandingView } from "@/components/modules/tenders/shared/LandingView";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

export default async function LocaleRootPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const resolvedLocale = isValidLocale(locale) ? locale : DEFAULT_LOCALE;
  return <LandingView locale={resolvedLocale} />;
}
