import { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  Bell,
  FileCheck2,
  FileSearch,
  FileUp,
  Gavel,
  LayoutDashboard,
  LogOut,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AnalyticsView, AlertsView } from "../features/analytics/AnalyticsAlertsView";
import { AskAiView } from "../features/ask-ai/AskAiView";
import { AuthPage } from "../features/auth/AuthPage";
import { DashboardView } from "../features/dashboard/DashboardView";
import { UploadAnalyzeView } from "../features/documents/UploadAnalyzeView";
import { LandingPage } from "../features/landing/LandingPage";
import { TenderDetailView } from "../features/tenders/TenderDetailView";
import { TendersDiscoveryView } from "../features/tenders/TendersDiscoveryView";
import { CompanyVaultView } from "../features/vault/CompanyVaultView";
import { apiClient, sessionStore, type StoredSession, type TenderQueryParams } from "../lib/api-client";
import { formatTierLabel } from "../lib/formatters";
import type {
  AlertItem,
  AnalyzeUploadResult,
  BidPacket,
  CategoryMaster,
  Organization,
  Tender,
  TenderEligibility,
  TenderSuggestion,
  TenderSummary,
  User,
  WebsiteLink,
} from "../types/api";

type WorkspaceView =
  | "dashboard"
  | "tenders"
  | "upload"
  | "detail"
  | "ask-ai"
  | "bid-builder"
  | "alerts"
  | "analytics"
  | "settings";

export function App() {
  const [sess, setSess] = useState<StoredSession | null>(() => sessionStore.get());
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState(false);
  const [authScreen, setAuthScreen] = useState<"" | "login" | "register">("");
  const [view, setView] = useState<WorkspaceView>("dashboard");
  const [detailTab, setDetailTab] = useState<string>("overview");
  const [searchQuery, setSearchQuery] = useState("");

  const [user, setUser] = useState<User | null>(sess?.user ?? null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [categories, setCategories] = useState<CategoryMaster[]>([]);
  const [summary, setSummary] = useState<TenderSummary | null>(null);
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [filters, setFilters] = useState<TenderQueryParams>({ limit: 20 });
  const [suggestions, setSuggestions] = useState<TenderSuggestion[]>([]);
  const [selectedTender, setSelectedTender] = useState<Tender | null>(null);
  const [latestAnalysis, setLatestAnalysis] = useState<AnalyzeUploadResult | null>(null);
  const [eligibility, setEligibility] = useState<TenderEligibility | null>(null);
  const [bidPacket, setBidPacket] = useState<BidPacket | null>(null);
  const [websites, setWebsites] = useState<WebsiteLink[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loadingList, setLoadingList] = useState(false);

  const loadWorkspace = useCallback(async () => {
    if (!sessionStore.get()) return;
    try {
      let [u, o, cats, sum, tList, sug, webList, alList] = await Promise.all([
        apiClient.me(),
        apiClient.getOrg(),
        apiClient.listCategories(),
        apiClient.getSummary(),
        apiClient.listTenders({ limit: 20 }),
        apiClient.getSuggestions(),
        apiClient.listWebsites(),
        apiClient.listAlerts(),
      ]);
      if (tList.items.length === 0) {
        await apiClient.syncLivePortals().catch(() => null);
        [sum, tList, sug, alList] = await Promise.all([
          apiClient.getSummary(),
          apiClient.listTenders({ limit: 20 }),
          apiClient.getSuggestions(),
          apiClient.listAlerts(),
        ]);
      }
      setUser(u);
      setOrg(o);
      setCategories(cats);
      setSummary(sum);
      setTenders(tList.items);
      setNextCursor(tList.next_cursor ?? null);
      setHasMore(tList.has_more);
      setSuggestions(sug.items);
      setWebsites(webList);
      setAlerts(alList.items);
      const firstTender = sug.items[0]?.tender ?? tList.items[0] ?? null;
      if (firstTender) {
        setSelectedTender((prev) => prev ?? firstTender);
      }
    } catch {
      sessionStore.clear();
      setSess(null);
    }
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      sessionStore.clear();
      setSess(null);
      setUser(null);
      setSessionExpiredNotice(true);
      setAuthScreen("login");
    };
    window.addEventListener("tender-intel:session-expired", handleExpired);
    return () => window.removeEventListener("tender-intel:session-expired", handleExpired);
  }, []);

  useEffect(() => {
    if (sess) void loadWorkspace();
  }, [sess, loadWorkspace]);

  // Refresh eligibility & bid packet preview whenever selectedTender changes
  useEffect(() => {
    if (!sess || !selectedTender) {
      setEligibility(null);
      setBidPacket(null);
      return;
    }
    void Promise.all([
      apiClient.getEligibility(selectedTender.id).catch(() => null),
      apiClient.getBid(selectedTender.id).catch(() => null),
    ]).then(([el, pkt]) => {
      setEligibility(el);
      setBidPacket(pkt);
    });
  }, [sess, selectedTender]);

  async function applyFilters(next: TenderQueryParams) {
    setFilters(next);
    setLoadingList(true);
    try {
      const res = await apiClient.listTenders(next);
      setTenders(res.items);
      setNextCursor(res.next_cursor ?? null);
      setHasMore(res.has_more);
    } finally {
      setLoadingList(false);
    }
  }

  async function loadMoreTenders() {
    if (!nextCursor) return;
    const res = await apiClient.listTenders({ ...filters, cursor: nextCursor });
    setTenders((prev) => [...prev, ...res.items]);
    setNextCursor(res.next_cursor ?? null);
    setHasMore(res.has_more);
  }

  function openTenderDetail(tender: Tender, tab = "overview") {
    setSelectedTender(tender);
    setDetailTab(tab);
    setView("detail");
    void apiClient.recordActivity(tender.id, "viewed").catch(() => undefined);
  }

  function handleLogout() {
    sessionStore.clear();
    setSess(null);
    setAuthScreen("");
  }

  if (!sess) {
    if (authScreen) {
      return (
        <AuthPage
          initialMode={authScreen}
          sessionExpiredNotice={sessionExpiredNotice}
          onBack={() => {
            setSessionExpiredNotice(false);
            setAuthScreen("");
          }}
          onSuccess={(newSess) => {
            setSessionExpiredNotice(false);
            setSess(newSess);
            setUser(newSess.user);
            setAuthScreen("");
          }}
        />
      );
    }
    return (
      <LandingPage
        onLoginClick={() => setAuthScreen("login")}
        onRegisterClick={() => setAuthScreen("register")}
      />
    );
  }

  const filteredLocalTenders = searchQuery.trim()
    ? tenders.filter(
        (t) =>
          t.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
          t.reference_number.toLowerCase().includes(searchQuery.toLowerCase()) ||
          t.category.toLowerCase().includes(searchQuery.toLowerCase()),
      )
    : tenders;

  const navItems: Array<{
    id: WorkspaceView;
    label: string;
    icon: typeof LayoutDashboard;
    badge?: number;
  }> = [
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
    { id: "tenders", label: "Browse Tenders", icon: FileSearch },
    { id: "upload", label: "Analyze PDF", icon: FileUp },
    { id: "ask-ai", label: "Ask AI", icon: Sparkles },
    { id: "bid-builder", label: "Bid Builder", icon: FileCheck2 },
    { id: "alerts", label: "Alerts", icon: Bell, badge: alerts.length || undefined },
    { id: "analytics", label: "Analytics", icon: BarChart3 },
    { id: "settings", label: "Company Vault", icon: Settings },
  ];

  return (
    <div className="workspace-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-icon">
            <Gavel size={18} />
          </div>
          <div>
            <div className="brand-title">Tender Intelligence</div>
            <div className="brand-sub">Find · Analyze · Bid &amp; Win</div>
          </div>
        </div>

        <nav className="side-nav">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              view === item.id || (view === "detail" && item.id === "tenders");
            return (
              <button
                key={item.id}
                type="button"
                className={`side-btn ${active ? "active" : ""}`}
                onClick={() => {
                  if (item.id === "bid-builder" && selectedTender) {
                    openTenderDetail(selectedTender, "requirements");
                  } else {
                    setView(item.id);
                  }
                }}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.badge ? <span className="side-badge">{item.badge}</span> : null}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="vault-card-mini">
            <span style={{ color: "#94a3b8" }}>{formatTierLabel(org?.organization_tier)}</span>
            <strong>{org?.name ?? "Organization"}</strong>
            <div style={{ marginTop: 6, color: "#cbd5e1", display: "flex", alignItems: "center", gap: 5 }}>
              <ShieldCheck size={13} color="#34d399" />
              {org?.gst_number ? "Vault Configured" : "Finish Vault Setup"}
            </div>
          </div>
          <button type="button" className="side-btn" onClick={handleLogout}>
            <LogOut size={16} /> <span>Sign Out</span>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="search-box">
            <Search size={16} color="#64748b" />
            <input
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                if (view !== "tenders") setView("tenders");
              }}
              placeholder="Search tenders by title, ref no, or category..."
            />
            <span className="kbd">Filter</span>
          </div>

          <div className="topbar-actions">
            <button className="icon-btn" type="button" onClick={() => setView("alerts")}>
              <Bell size={17} />
              {alerts.length > 0 && <span className="dot">{alerts.length}</span>}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              style={{ padding: "6px 12px", fontSize: 13 }}
              onClick={() => setView("settings")}
            >
              {user?.full_name ?? "Account"}
            </button>
          </div>
        </header>

        <main className="page-content">
          {view === "dashboard" && (
            <DashboardView
              org={org}
              summary={summary}
              tenders={tenders}
              suggestions={suggestions}
              selectedTender={selectedTender}
              eligibility={eligibility}
              bidPacket={bidPacket}
              onSelectTender={setSelectedTender}
              onOpenTenderDetail={openTenderDetail}
              onNavigate={(target) => {
                if (target === "bid-builder" && selectedTender) {
                  openTenderDetail(selectedTender, "requirements");
                } else {
                  setView(target);
                }
              }}
            />
          )}

          {view === "tenders" && (
            <TendersDiscoveryView
              categories={categories}
              tenders={filteredLocalTenders}
              suggestions={suggestions}
              filters={filters}
              hasMore={hasMore}
              loading={loadingList}
              onFiltersChange={applyFilters}
              onLoadMore={loadMoreTenders}
              onOpenDetail={(t) => openTenderDetail(t, "overview")}
              onOpenUpload={() => setView("upload")}
              onLiveFeedSynced={loadWorkspace}
            />
          )}

          {view === "upload" && (
            <UploadAnalyzeView
              defaultTier={org?.organization_tier}
              onAnalyzed={async (result) => {
                setLatestAnalysis(result);
                setTenders((prev) => [
                  result.tender,
                  ...prev.filter((x) => x.id !== result.tender.id),
                ]);
                setSelectedTender(result.tender);
                setEligibility(result.eligibility);
                setBidPacket(result.bid_packet);
                setDetailTab("requirements");
                setView("detail");
                void apiClient.getSummary().then(setSummary).catch(() => undefined);
              }}
            />
          )}

          {view === "detail" && selectedTender && (
            <TenderDetailView
              tender={selectedTender}
              org={org}
              initialTab={detailTab}
              initialAnalysis={latestAnalysis}
              onBack={() => setView("tenders")}
              onOpenVault={() => setView("settings")}
            />
          )}

          {view === "bid-builder" && !selectedTender && (
            <div className="card">
              <h2 style={{ marginTop: 0 }}>Select a Tender for Bid Packet Generation</h2>
              <p style={{ color: "#64748b" }}>
                Browse live tenders or upload a tender PDF first, then click{" "}
                <strong>Requirements &amp; Bid Maker</strong>.
              </p>
              <button className="btn btn-primary" type="button" onClick={() => setView("tenders")}>
                Browse Live Tenders →
              </button>
            </div>
          )}

          {view === "ask-ai" && (
            <AskAiView
              tenders={tenders}
              selectedTenderId={selectedTender?.id ?? ""}
              onSelectTenderId={(id) =>
                setSelectedTender(tenders.find((t) => t.id === id) ?? null)
              }
            />
          )}

          {view === "alerts" && (
            <AlertsView
              alerts={alerts}
              onOpenTenderId={(tid) => {
                const match = tenders.find((t) => t.id === tid);
                if (match) openTenderDetail(match, "overview");
              }}
            />
          )}

          {view === "analytics" && <AnalyticsView summary={summary} />}

          {view === "settings" && user && org && (
            <CompanyVaultView
              user={user}
              org={org}
              categories={categories}
              websites={websites}
              onRefreshWebsites={async () => {
                setWebsites(await apiClient.listWebsites());
                setAlerts((await apiClient.listAlerts()).items);
              }}
              onUserSaved={setUser}
              onOrgSaved={setOrg}
            />
          )}
        </main>
      </div>

      <nav className="mobile-nav">
        {navItems.slice(0, 5).map((item) => {
          const Icon = item.icon;
          const active = view === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={active ? "active" : ""}
              onClick={() => setView(item.id)}
            >
              <Icon size={17} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
