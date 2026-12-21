import { useState } from "react";

export type Tender = {
  id: string;
  title: string;
  buyer: string;
  location: string;
  source: string;
  value: number; // rupees
  publishedAt: string; // ISO date
  deadline: string; // ISO date
  eligibility: "pass" | "unknown" | "fail";
  matchScore?: number;
};

type Role = "vendor" | "reviewer" | "admin";

type DashboardProps = {
  tenders?: Tender[];
  userName?: string;
  role?: Role;
  onOpenTender?: (id: string) => void;
  onNavigate?: (page: string) => void;
  onLogout?: () => void;
};

const DAY = 86_400_000;
const fromNow = (days: number) => new Date(Date.now() + days * DAY).toISOString();

// Sample data. Pass your API data through the `tenders` prop.
const sampleTenders: Tender[] = [
  { id: "1", title: "Road repair and resurfacing", buyer: "PWD", location: "Amravati", source: "MahaTenders", value: 24_000_000, publishedAt: fromNow(-0.2), deadline: fromNow(3), eligibility: "pass", matchScore: 92 },
  { id: "2", title: "School building construction", buyer: "Zilla Parishad", location: "Pune", source: "CPPP", value: 51_000_000, publishedAt: fromNow(-0.5), deadline: fromNow(6), eligibility: "unknown", matchScore: 68 },
  { id: "3", title: "Water pipeline extension", buyer: "Municipal Corporation", location: "Nagpur", source: "MahaTenders", value: 98_000_000, publishedAt: fromNow(-3), deadline: fromNow(2), eligibility: "fail" },
  { id: "4", title: "Solar street light supply", buyer: "Nagar Parishad", location: "Akola", source: "GeM", value: 8_500_000, publishedAt: fromNow(-0.1), deadline: fromNow(15), eligibility: "pass", matchScore: 87 },
  { id: "5", title: "Station platform shed works", buyer: "Central Railway", location: "Bhusawal", source: "IREPS", value: 36_000_000, publishedAt: fromNow(-5), deadline: fromNow(5), eligibility: "pass", matchScore: 79 },
];

const badge = {
  pass: { label: "Eligible", style: "bg-green-50 text-green-700 ring-green-600/20" },
  unknown: { label: "Needs review", style: "bg-orange-50 text-orange-700 ring-orange-600/20" },
  fail: { label: "Not eligible", style: "bg-red-50 text-red-700 ring-red-600/20" },
};

const formatValue = (v: number) =>
  v >= 10_000_000 ? `₹${(v / 10_000_000).toFixed(1)} Cr` : `₹${(v / 100_000).toFixed(1)} L`;

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });

const daysLeft = (iso: string) => Math.ceil((new Date(iso).getTime() - Date.now()) / DAY);

const navByRole: Record<Role, string[]> = {
  vendor: ["Dashboard", "Tenders", "Matches", "Saved", "Profile"],
  reviewer: ["Dashboard", "Tenders", "Requirement review", "OCR queue", "Verification"],
  admin: ["Dashboard", "Tenders", "Sources & jobs", "Users", "Audit logs"],
};

function TenderRow({ t, onOpen }: { t: Tender; onOpen?: (id: string) => void }) {
  const left = daysLeft(t.deadline);
  return (
    <button type="button" onClick={() => onOpen?.(t.id)}
      className="flex w-full flex-col gap-3 px-5 py-4 text-left transition hover:bg-slate-50 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <p className="font-medium text-slate-900">{t.title}</p>
        <p className="mt-1 text-xs text-slate-500">{t.buyer} · {t.location} · {t.source}</p>
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs">
        <span className="font-semibold text-slate-700">{formatValue(t.value)}</span>
        <span className={left <= 7 ? "font-medium text-red-600" : "text-slate-500"}>
          {formatDate(t.deadline)} ({left}d left)
        </span>
        {t.matchScore != null && t.eligibility !== "fail" && (
          <span className="font-semibold text-[#1E3A5F]">{t.matchScore}% match</span>
        )}
        <span className={`rounded-full px-2.5 py-1 font-medium ring-1 ring-inset ${badge[t.eligibility].style}`}>
          {badge[t.eligibility].label}
        </span>
      </div>
    </button>
  );
}

export default function DashboardPage({
  tenders = sampleTenders,
  userName = "User",
  role = "vendor",
  onOpenTender,
  onNavigate,
  onLogout,
}: DashboardProps) {
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<"new" | "closing" | "matches">("new");
  const [menuOpen, setMenuOpen] = useState(false);

  const open = tenders.filter((t) => new Date(t.deadline).getTime() > Date.now());
  const lists = {
    new: open
      .filter((t) => Date.now() - new Date(t.publishedAt).getTime() <= DAY)
      .sort((a, b) => b.publishedAt.localeCompare(a.publishedAt)),
    closing: open
      .filter((t) => daysLeft(t.deadline) <= 7)
      .sort((a, b) => a.deadline.localeCompare(b.deadline)),
    matches: open
      .filter((t) => t.eligibility === "pass")
      .sort((a, b) => (b.matchScore ?? 0) - (a.matchScore ?? 0)),
  };

  const tabs = [
    { key: "new", label: "New tenders", hint: "Published in the last 24 hours", icon: "📥" },
    { key: "closing", label: "Closing soon", hint: "Deadline within 7 days", icon: "⏰" },
    { key: "matches", label: "Best matches", hint: "Eligible, highest score first", icon: "🎯" },
  ] as const;

  const q = query.trim().toLowerCase();
  const visible = lists[tab].filter((t) =>
    [t.title, t.buyer, t.location, t.source].join(" ").toLowerCase().includes(q)
  );

  return (
    <div className="min-h-screen bg-slate-50 lg:flex">
      {menuOpen && (
        <div className="fixed inset-0 z-20 bg-black/40 lg:hidden" onClick={() => setMenuOpen(false)} />
      )}

      <aside className={`${menuOpen ? "flex" : "hidden"} fixed inset-y-0 left-0 z-30 w-64 flex-col bg-[#1E3A5F] p-5 text-white lg:sticky lg:top-0 lg:flex lg:h-screen`}>
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-amber-400 font-bold text-[#10243D]">TI</span>
          <div>
            <p className="font-semibold leading-tight">Tender Intelligence</p>
            <p className="text-xs text-white/60">Team Omen</p>
          </div>
        </div>
        <nav className="mt-10 space-y-1">
          {navByRole[role].map((item) => (
            <button key={item} type="button"
              onClick={() => { setMenuOpen(false); onNavigate?.(item); }}
              className={`w-full rounded-xl px-4 py-2.5 text-left text-sm transition ${
                item === "Dashboard"
                  ? "bg-white/15 font-medium"
                  : "text-white/75 hover:bg-white/10 hover:text-white"
              }`}>
              {item}
            </button>
          ))}
        </nav>
        <button type="button" onClick={onLogout}
          className="mt-auto rounded-xl px-4 py-2.5 text-left text-sm text-white/75 hover:bg-white/10 hover:text-white">
          Log out
        </button>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-5 py-4 lg:px-8">
          <button type="button" onClick={() => setMenuOpen(true)} aria-label="Open menu"
            className="rounded-lg border border-slate-200 px-3 py-2 lg:hidden">☰</button>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder="Search this list..." aria-label="Search tenders"
            className="w-full max-w-md rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none focus:border-[#1E3A5F] focus:ring-4 focus:ring-[#1E3A5F]/10" />
          <span className="ml-auto grid h-10 w-10 shrink-0 place-items-center rounded-full bg-[#1E3A5F] text-sm font-semibold text-white">
            {userName.charAt(0).toUpperCase()}
          </span>
        </header>

        <main className="p-5 lg:p-8">
          <div className="relative overflow-hidden rounded-2xl bg-[#10243D] bg-cover bg-center p-7 text-white"
            style={{ backgroundImage: "linear-gradient(90deg, rgba(11,27,48,.95), rgba(30,58,95,.7)), url(https://images.unsplash.com/photo-1504307651254-35680f356dfd?auto=format&fit=crop&w=1400&q=80)" }}>
            <h1 className="text-2xl font-semibold">Welcome back, {userName}</h1>
            <p className="mt-2 text-sm text-slate-300">
              {lists.closing.length} {lists.closing.length === 1 ? "tender closes" : "tenders close"} in the next 7 days.
            </p>
          </div>

          <div className="mt-6 grid gap-4 md:grid-cols-3">
            {tabs.map((item) => (
              <button key={item.key} type="button" onClick={() => setTab(item.key)}
                aria-pressed={tab === item.key}
                className={`rounded-2xl border p-5 text-left transition ${
                  tab === item.key
                    ? "border-[#1E3A5F] bg-[#1E3A5F] text-white shadow-lg shadow-[#1E3A5F]/20"
                    : "border-slate-200 bg-white text-slate-900 hover:border-[#1E3A5F]/40"
                }`}>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">{item.label}</span>
                  <span className="text-xl">{item.icon}</span>
                </div>
                <p className="mt-3 text-3xl font-semibold">{lists[item.key].length}</p>
                <p className={`mt-1 text-xs ${tab === item.key ? "text-white/70" : "text-slate-500"}`}>{item.hint}</p>
              </button>
            ))}
          </div>

          <section className="mt-6 overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <h2 className="font-semibold text-slate-900">{tabs.find((x) => x.key === tab)?.label}</h2>
              <button type="button" onClick={() => onNavigate?.("Tenders")}
                className="text-sm font-medium text-[#1E3A5F] hover:underline">View all</button>
            </div>
            {visible.length ? (
              <div className="divide-y divide-slate-100">
                {visible.map((t) => <TenderRow key={t.id} t={t} onOpen={onOpenTender} />)}
              </div>
            ) : (
              <p className="px-5 py-12 text-center text-sm text-slate-500">No tenders found.</p>
            )}
          </section>

          <p className="mt-4 text-xs text-slate-400">
            Always verify deadlines and corrigenda on the official tender portal before bidding.
          </p>
        </main>
      </div>
    </div>
  );
}