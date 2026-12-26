"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AuthPage } from "@/components/modules/tenders/shared/AuthPage";
import { DEFAULT_LOCALE, isValidLocale } from "@/i18n";

function LoginInner() {
  const params = useParams<{ locale?: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  const initialMode = searchParams.get("mode") === "register" ? "register" : "login";

  return (
    <AuthPage
      initialMode={initialMode}
      onSuccess={() => router.replace(`/${locale}/tenders`)}
      onBack={() => router.push(`/${locale}`)}
    />
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
