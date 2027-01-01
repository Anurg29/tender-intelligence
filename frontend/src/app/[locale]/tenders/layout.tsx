"use client";

import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import {
  Bell,
  FileSearch,
  FileUp,
  Gavel,
  LayoutDashboard,
  LogOut,
  Scale,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { TendersProvider, useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { DEFAULT_LOCALE, getMessages, isValidLocale, type Locale } from "@/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { apiClient, sessionStore } from "@/lib/api/tenders/api-client";
import { formatTierLabel } from "@/lib/services/tenders/formatters";
import { computeVaultCompleteness } from "@/lib/services/tenders/vault-score";

function TendersShell({ locale, children }: { locale: Locale; children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const searchRef = useRef<HTMLInputElement | null>(null);
  const { ready, user, org, alerts, error, refresh, searchQuery, setSearchQuery } =
    useTendersContext();
  const t = getMessages(locale);

  useEffect(() => {
    if (ready && !sessionStore.get()) {
      router.replace(`/${locale}/login`);
    }
  }, [ready, locale, router]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (!ready || !sessionStore.get()) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", color: "#475569" }}>
        <div style={{ display: "grid", justifyItems: "center", gap: 12 }}>
          <Spinner color="#2563eb" scale={1.45} label="Loading workspace..." />
          <span style={{ fontSize: 14, fontWeight: 600 }}>Loading workspace...</span>
        </div>
      </div>
    );
  }

  const base = `/${locale}/tenders`;
  const vaultStats = computeVaultCompleteness(org);
  const queryClient = useQueryClient();
  const altLocale: Locale = locale === "en" ? "mr" : "en";
  const altPath = pathname?.replace(/^\/(en|mr)/, `/${altLocale}`) || `/${altLocale}/tenders`;

  const navItems = [
    { href: base, label: t.nav.dashboard, icon: LayoutDashboard, exact: true },
    { href: `${base}/browse`, label: t.nav.browse, icon: FileSearch },
    { href: `${base}/compare`, label: "Compare", icon: Scale },
    { href: `${base}/ask-ai`, label: t.nav.askAi, icon: Sparkles },
    { href: `${base}/alerts`, label: t.nav.alerts, icon: Bell, badge: alerts.length || undefined },
    { href: `${base}/vault`, label: t.nav.vault, icon: Settings },
  ];

  function handleLogout() {
    void apiClient.logout().finally(() => {
      queryClient.clear();
      router.replace(`/${locale}/login`);
    });
  }

  return (
    <div className="workspace-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-icon">
            <Gavel size={18} />
          </div>
          <div>
            <div className="brand-title">{t.brandTitle}</div>
            <div className="brand-sub">{t.brandSub}</div>
          </div>
        </div>

        <nav className="side-nav">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = item.exact
              ? pathname === item.href
              : pathname === item.href || pathname?.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`side-btn ${active ? "active" : ""}`}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.badge ? <span className="side-badge">{item.badge}</span> : null}
              </Link>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <Link href={`${base}/vault`} className="vault-card-mini" style={{ textDecoration: "none" }}>
            <span style={{ color: "#94a3b8" }}>{formatTierLabel(org?.organization_tier)}</span>
            <strong style={{ color: "#ffffff" }}>{org?.name ?? "Organization"}</strong>
            <div
              style={{
                marginTop: 6,
                color: "#cbd5e1",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                fontSize: 12,
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <ShieldCheck size={13} color={vaultStats.isComplete ? "#34d399" : "#fbbf24"} />
                {vaultStats.isComplete ? t.vaultReady : t.finishVault}
              </span>
              <span className="mono" style={{ fontSize: 11, color: "#93c5fd" }}>
                {vaultStats.score}%
              </span>
            </div>
            <div className="vault-progress-track">
              <div className="vault-progress-fill" style={{ width: `${vaultStats.score}%` }} />
            </div>
          </Link>

          <button type="button" className="side-btn" onClick={handleLogout}>
            <LogOut size={16} /> <span>{t.nav.signOut}</span>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="search-box">
            <Search size={16} color="#64748b" />
            <input
              ref={searchRef}
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                if (pathname !== `${base}/browse`) {
                  router.push(`${base}/browse`);
                }
              }}
              placeholder={t.searchPlaceholder}
            />
            <span className="kbd">Ctrl + K</span>
          </div>

          <div className="topbar-actions">
            <Link href={altPath} className="btn btn-secondary" style={{ padding: "6px 10px", fontSize: 12.5 }}>
              {locale === "en" ? "मराठी" : "EN"}
            </Link>
            <Link href={`${base}/alerts`} className="icon-btn" aria-label="Alerts">
              <Bell size={17} />
              {alerts.length > 0 && <span className="dot">{alerts.length}</span>}
            </Link>
            <Link href={`${base}/upload`} style={{ textDecoration: "none" }}>
              <Button variant="primary" size="sm" leftIcon={<FileUp size={14} />}>
                Upload PDF
              </Button>
            </Link>
            <Link
              href={`${base}/vault`}
              className="btn btn-secondary"
              style={{ padding: "6px 12px", fontSize: 13 }}
            >
              {user?.full_name ?? "Account"}
            </Link>
          </div>
        </header>

        <main className="page-content">
          {error && (
            <div className="notice-banner notice-error" style={{ marginBottom: 14, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>{error}</span>
              <button className="btn btn-secondary" type="button" onClick={() => void refresh()}>
                Retry
              </button>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}

export default function TendersLayout({ children }: { children: ReactNode }) {
  const params = useParams<{ locale?: string }>();
  const locale = params?.locale && isValidLocale(params.locale) ? params.locale : DEFAULT_LOCALE;
  return (
    <TendersProvider>
      <TendersShell locale={locale}>{children}</TendersShell>
    </TendersProvider>
  );
}
