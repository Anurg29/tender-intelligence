import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BellRing,
  CheckCircle2,
  ChevronRight,
  FileCheck2,
  FileSearch,
  FileText,
  Gavel,
  Globe,
  IndianRupee,
  Mail,
  MapPin,
  Search,
  ShieldCheck,
  Users,
} from "lucide-react";
import { LiveBidAgentHero } from "./LiveBidAgentHero";

interface Props {
  onLoginClick: () => void;
  onRegisterClick: () => void;
}

const PORTALS = [
  "GeM",
  "CPPP",
  "MahaTenders",
  "IREPS",
  "NHAI",
  "PSU Portals",
];

type SectorKey = "civil" | "solar" | "it";

const SECTOR_TENDERS: Record<
  SectorKey,
  {
    label: string;
    items: Array<{
      code: string;
      title: string;
      meta: string;
      value: string;
      badge: string;
      badgeClass: string;
    }>;
  }
> = {
  civil: {
    label: "Civil Works",
    items: [
      {
        code: "DEMO-101",
        title: "Road resurfacing in Amravati",
        meta: "MahaTenders · Closes 28 Dec",
        value: "₹1.20 Cr",
        badge: "MSME Exempt",
        badgeClass: "bg-[#dcfce7] text-[#166534]",
      },
      {
        code: "DEMO-102",
        title: "Drain repairs in Nagpur",
        meta: "CPPP · Closes 04 Jan",
        value: "₹46 Lakh",
        badge: "Review",
        badgeClass: "bg-[#fef0c7] text-[#8a5300]",
      },
      {
        code: "DEMO-103",
        title: "Footpath works in Akola",
        meta: "MahaTenders · Closes 08 Jan",
        value: "₹32 Lakh",
        badge: "EMD Verified",
        badgeClass: "bg-[#e3ecff] text-[#244bb5]",
      },
    ],
  },
  solar: {
    label: "Solar & Energy",
    items: [
      {
        code: "SOL-204",
        title: "Rooftop solar plant — District Hospital",
        meta: "GeM · Closes 30 Dec",
        value: "₹85 Lakh",
        badge: "MSME Exempt",
        badgeClass: "bg-[#dcfce7] text-[#166534]",
      },
      {
        code: "SOL-209",
        title: "Solar street lights (Ward 4–12)",
        meta: "MahaTenders · Closes 06 Jan",
        value: "₹28 Lakh",
        badge: "Eligible",
        badgeClass: "bg-[#dcfce7] text-[#166534]",
      },
      {
        code: "SOL-212",
        title: "Grid-tied solar AMC (3 years)",
        meta: "CPPP · Closes 12 Jan",
        value: "₹19 Lakh",
        badge: "Review",
        badgeClass: "bg-[#fef0c7] text-[#8a5300]",
      },
    ],
  },
  it: {
    label: "IT & Services",
    items: [
      {
        code: "IT-311",
        title: "Campus LAN & Wi-Fi modernization",
        meta: "GeM · Closes 02 Jan",
        value: "₹64 Lakh",
        badge: "Eligible",
        badgeClass: "bg-[#dcfce7] text-[#166534]",
      },
      {
        code: "IT-318",
        title: "Municipal portal AMC & cloud hosting",
        meta: "CPPP · Closes 09 Jan",
        value: "₹42 Lakh",
        badge: "EMD Verified",
        badgeClass: "bg-[#e3ecff] text-[#244bb5]",
      },
      {
        code: "IT-322",
        title: "CCTV command center maintenance",
        meta: "PSU Portal · Closes 15 Jan",
        value: "₹1.05 Cr",
        badge: "Review",
        badgeClass: "bg-[#fef0c7] text-[#8a5300]",
      },
    ],
  },
};

const WORKFLOW_CARDS = [
  {
    icon: Search,
    eyebrow: "Discovery",
    title: "All-portal tender radar",
    desc: "Filter GeM, CPPP, MahaTenders, IREPS & NHAI opportunities by state, sector, value, and closing date.",
    tag: "5+ portals synced",
  },
  {
    icon: FileSearch,
    eyebrow: "Analysis",
    title: "Clause-cited RFP Q&A",
    desc: "Ask compliance questions across 1,000+ page tender PDFs and verify every answer with exact page citations.",
    tag: "Zero guesswork",
  },
  {
    icon: ShieldCheck,
    eyebrow: "Eligibility",
    title: "MSME & turnover match",
    desc: "Compare NIT requirements directly against your GST, PAN, Udyam, turnover, and past project vault.",
    tag: "GFR 2017 ready",
  },
  {
    icon: FileText,
    eyebrow: "Bid Builder",
    title: "Reusable annexure drafts",
    desc: "Generate cover letters, declarations, capability profiles, and EMD waiver forms in seconds.",
    tag: "PDF + DOCX export",
  },
  {
    icon: Users,
    eyebrow: "Collaboration",
    title: "Clear team ownership",
    desc: "Keep technical reviews, finance approvals, and final submission checks visible in one shared workspace.",
    tag: "Role-based checks",
  },
  {
    icon: BellRing,
    eyebrow: "Tracking",
    title: "Deadlines & corrigendums",
    desc: "Stay ahead of portal updates, extension notices, and closing-week alerts before submission day.",
    tag: "4-hour sync queue",
  },
];

const FAQS = [
  {
    q: "How does Tender Intelligence handle long 500+ page RFP PDFs?",
    a: "PDFs are parsed, chunked, and indexed so you can ask targeted questions about turnover, EMD, technical criteria, or penalty clauses and receive answers with exact page citations.",
  },
  {
    q: "Does it automatically detect MSME Udyam EMD exemptions?",
    a: "Yes. When your Company Vault has MSME/Udyam details configured, tenders are automatically checked for EMD waiver clauses and flagged with supporting declaration drafts.",
  },
  {
    q: "Which government portals are supported?",
    a: "The platform tracks GeM, CPPP (eprocure.gov.in), MahaTenders, Indian Railways (IREPS), NHAI, and custom portal URLs through the scheduled sync queue.",
  },
  {
    q: "Can we export ready-to-submit bid documents?",
    a: "Yes. The Bid Builder compiles required document checklists, cover letters, capability profiles, and compliance undertakings into downloadable PDF and Word (DOCX) packets.",
  },
  {
    q: "How do I get started with my company tenders?",
    a: "Click Create Workspace to register your organization, configure your GST, PAN, and Udyam details in the Company Vault, and immediately start analyzing NIT/RFP PDFs and portal tenders.",
  },
];

function Reveal({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.14 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      className={`ti-reveal ${visible ? "ti-visible" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

export function LandingPage({ onLoginClick, onRegisterClick }: Props) {
  const [sector, setSector] = useState<SectorKey>("civil");
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const activeSector = SECTOR_TENDERS[sector];

  return (
    <div className="min-h-screen bg-[#e4eeec] text-[#0b252c]">
      {/* Sticky High-Contrast Dark Teal Navbar */}
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#08242b]/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <a
            href="#"
            className="flex items-center gap-2.5 text-white no-underline"
          >
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-[#0d353e] text-[#5ec7b2] ring-1 ring-inset ring-white/10">
              <Gavel size={18} />
            </div>
            <span className="text-[17px] font-bold tracking-[-0.01em] text-white">
              Tender Intelligence
            </span>
          </a>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-6 text-[13.5px] font-medium text-[#c5d7db] md:flex"
          >
            <a href="#discover" className="transition-colors hover:text-white">
              Discover
            </a>
            <a href="#decision" className="transition-colors hover:text-white">
              Bid / No-Bid
            </a>
            <a href="#workflow" className="transition-colors hover:text-white">
              Workflow
            </a>
            <a href="#faqs" className="transition-colors hover:text-white">
              FAQs
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onLoginClick}
              className="rounded-lg px-3.5 py-2 text-[13.5px] font-semibold text-[#d4e3e6] transition-colors hover:bg-white/10 hover:text-white"
            >
              Login
            </button>
            <button
              type="button"
              onClick={onRegisterClick}
              className="rounded-lg bg-[#0a6e62] px-4 py-2 text-[13.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#0d8678]"
            >
              Get Started
            </button>
          </div>
        </div>
      </header>

      {/* HERO — Dark editorial stage + Live AI Bid Agent Simulator */}
      <section className="relative overflow-hidden bg-gradient-to-b from-[#08242b] via-[#0a2f38] to-[#08242b] text-white">
        <div
          aria-hidden="true"
          className="ti-grid-pattern pointer-events-none absolute inset-0 opacity-60"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-0 h-[440px] w-[780px] -translate-x-1/2 rounded-full bg-[#0a6e62]/24 blur-3xl"
        />

        <div className="relative mx-auto max-w-6xl px-5 pb-16 pt-14 sm:px-8 sm:pt-18 lg:pb-20">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/8 px-3.5 py-1 text-[12px] font-semibold text-[#7ec9b8] backdrop-blur-sm">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#34d399] opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#34d399]" />
              </span>
              Built for Indian MSMEs &amp; Enterprises
            </span>

            <h1 className="mt-5 text-[38px] font-bold leading-[1.06] tracking-[-0.03em] text-white sm:text-[52px] lg:text-[56px]">
              AI Tender Intelligence{" "}
              <span className="text-[#5ec7b2]">&amp; Bid Preparation</span>
            </h1>

            <p className="mx-auto mt-5 max-w-2xl text-[16.5px] leading-relaxed text-[#b8cfd4]">
              Discover opportunities across government portals, verify every
              clause from your RFP PDF, and assemble ready-to-submit bid packets
              in minutes.
            </p>

            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={onRegisterClick}
                className="inline-flex items-center gap-2 rounded-lg bg-[#0a6e62] px-6 py-3 text-[14.5px] font-semibold text-white shadow-sm transition-all hover:bg-[#0d8678] hover:shadow-lg"
              >
                Create Workspace
                <ArrowRight size={16} />
              </button>
              <button
                type="button"
                onClick={onLoginClick}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/20 bg-white/8 px-6 py-3 text-[14.5px] font-semibold text-white transition-all hover:border-white/35 hover:bg-white/15"
              >
                Sign In
                <ArrowUpRight size={15} />
              </button>
            </div>
          </div>

          {/* Interactive Live AI Bid Agent */}
          <div className="mt-12">
            <LiveBidAgentHero />
          </div>

          <div className="mt-8 flex justify-center">
            <a
              href="#discover"
              className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#84afb7] transition-colors hover:text-[#5ec7b2]"
            >
              Scroll to explore
              <ArrowDown size={13} />
            </a>
          </div>
        </div>
      </section>

      {/* Portal Ecosystem Strip */}
      <section className="border-y border-white/10 bg-[#0b2f38]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-8">
          <span className="text-[11.5px] font-semibold uppercase tracking-[0.12em] text-[#7ec9b8]">
            Tracking major Indian portals
          </span>
          <div className="flex flex-wrap items-center gap-2.5">
            {PORTALS.map((portal) => (
              <span
                key={portal}
                className="rounded-full border border-white/15 bg-white/8 px-3.5 py-1 text-[12.5px] font-semibold text-[#e4f0f2]"
              >
                {portal}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* CHAPTER 01 — Interactive Discovery Showcase (Light Band) */}
      <section id="discover" className="bg-[#e4eeec] py-20">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[0.88fr_1.12fr]">
          <Reveal>
            <span className="mono text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#08695c]">
              01 / Discover &amp; Shortlist
            </span>
            <h2 className="mt-3 text-[32px] font-bold leading-[1.12] tracking-[-0.025em] text-[#08242b] sm:text-[38px]">
              The right opportunities.{" "}
              <span className="text-[#0a6e62]">Filtered fast.</span>
            </h2>
            <p className="mt-4 text-[15.5px] leading-relaxed text-[#465c63]">
              Skip manual portal hopping. Filter live tenders by sector, state,
              EMD waiver, and deadline — and shortlist promising bids in one
              click.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-5">
              <button
                type="button"
                onClick={onRegisterClick}
                className="inline-flex items-center gap-1.5 text-[14.5px] font-semibold text-[#08695c] underline decoration-[#08695c]/40 underline-offset-4 transition-colors hover:text-[#05463d]"
              >
                Start discovering tenders
                <ArrowUpRight size={15} />
              </button>
              <span className="text-[12.5px] font-medium text-[#60767c]">
                Find · Shortlist · Begin
              </span>
            </div>
          </Reveal>

          {/* Tilted Interactive Sector Card */}
          <Reveal className="relative">
            <div className="ti-float-delayed pointer-events-none absolute -right-2 -top-4 z-20 hidden rounded-full border border-[#b9d6d0] bg-white/95 px-3.5 py-1.5 text-[12px] font-semibold text-[#08695c] shadow-lg backdrop-blur-sm sm:inline-flex sm:items-center sm:gap-1.5">
              <CheckCircle2 size={14} className="text-[#059669]" />
              Opportunity matched · 1/3
            </div>

            <div className="rounded-2xl border border-[#c6d7d5] bg-white p-5 shadow-[0_24px_60px_rgba(8,36,43,0.12)] transition-transform duration-500 sm:p-6 lg:-rotate-1 lg:hover:rotate-0">
              {/* Clickable Sector Tabs */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e4ecef] pb-4">
                <div className="flex flex-wrap gap-1.5">
                  {(Object.keys(SECTOR_TENDERS) as SectorKey[]).map((key) => {
                    const active = sector === key;
                    return (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setSector(key)}
                        className={`rounded-full px-3.5 py-1.5 text-[12.5px] font-semibold transition-all ${
                          active
                            ? "bg-[#08242b] text-white shadow-xs"
                            : "bg-[#eef3f3] text-[#455c63] hover:bg-[#dce8e6] hover:text-[#08242b]"
                        }`}
                      >
                        {SECTOR_TENDERS[key].label}
                      </button>
                    );
                  })}
                </div>
                <span className="mono text-[11px] font-semibold text-[#64787e]">
                  {activeSector.items.length} matches
                </span>
              </div>

              {/* Dynamic Tender Rows */}
              <div className="mt-4 grid gap-2.5">
                {activeSector.items.map((row) => (
                  <div
                    key={row.code}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e2eaec] bg-[#f7faf9] px-4 py-3 transition-colors hover:border-[#0a6e62]/40 hover:bg-white"
                  >
                    <div className="min-w-0">
                      <div className="text-[14.5px] font-semibold text-[#08242b]">
                        {row.title}
                      </div>
                      <div className="mono mt-0.5 text-[11.5px] text-[#64787e]">
                        {row.code} · {row.meta}
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-[13.5px] font-bold text-[#08242b]">
                        {row.value}
                      </span>
                      <span
                        className={`rounded-md px-2.5 py-0.5 text-[11.5px] font-semibold ${row.badgeClass}`}
                      >
                        {row.badge}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* CHAPTER 02 — Dark Navy-Teal Bid / No-Bid Decision Stage */}
      <section
        id="decision"
        className="relative overflow-hidden bg-gradient-to-br from-[#08242b] via-[#0a2f38] to-[#061c22] py-20 text-white"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute right-0 top-10 h-[360px] w-[360px] rounded-full bg-[#0a6e62]/20 blur-3xl"
        />

        <div className="relative mx-auto max-w-6xl px-5 sm:px-8">
          <Reveal className="max-w-2xl">
            <span className="mono text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#5ec7b2]">
              02 / Bid or No-Bid
            </span>
            <h2 className="mt-3 text-[32px] font-bold leading-[1.12] tracking-[-0.025em] text-white sm:text-[38px]">
              Decide before you{" "}
              <span className="text-[#5ec7b2]">commit a week of effort.</span>
            </h2>
            <p className="mt-4 text-[15.5px] leading-relaxed text-[#b5cbd0]">
              Every tender condition is scored against your actual company
              profile so leadership can approve or pass with full clarity.
            </p>
          </Reveal>

          {/* 3 Rising Tilted Cards */}
          <div className="mt-12 grid items-stretch gap-5 md:grid-cols-3">
            <Reveal>
              <div className="flex h-full flex-col rounded-2xl border border-white/12 bg-[#0d353e]/80 p-6 backdrop-blur-sm transition-transform duration-300 lg:-rotate-1 lg:hover:rotate-0">
                <span className="mono text-[11px] font-semibold uppercase tracking-[0.1em] text-[#7ec9b8]">
                  01 / Tender Conditions
                </span>
                <h3 className="mt-3 text-[19px] font-bold text-white">
                  Clauses extracted
                </h3>
                <ul className="mt-4 grid gap-2.5 p-0 text-[13.5px] text-[#cfe1e4]">
                  <li className="flex items-center justify-between border-b border-white/10 pb-2">
                    <span>Avg. Turnover</span>
                    <span className="mono font-semibold text-white">₹35L</span>
                  </li>
                  <li className="flex items-center justify-between border-b border-white/10 pb-2">
                    <span>EMD Clause</span>
                    <span className="font-semibold text-[#5ec7b2]">
                      MSME Waiver
                    </span>
                  </li>
                  <li className="flex items-center justify-between">
                    <span>Past Works</span>
                    <span className="font-semibold text-white">2 Required</span>
                  </li>
                </ul>
              </div>
            </Reveal>

            <Reveal>
              <div className="flex h-full flex-col rounded-2xl border border-[#5ec7b2]/30 bg-[#10404a]/90 p-6 backdrop-blur-sm transition-transform duration-300 lg:-translate-y-2 lg:rotate-[0.5deg] lg:hover:rotate-0">
                <span className="mono text-[11px] font-semibold uppercase tracking-[0.1em] text-[#7ec9b8]">
                  02 / Company Capability
                </span>
                <h3 className="mt-3 text-[19px] font-bold text-white">
                  Vault checked
                </h3>
                <ul className="mt-4 grid gap-2.5 p-0 text-[13.5px] text-[#cfe1e4]">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 size={15} className="text-[#34d399]" />
                    <span>FY24–26 Turnover: ₹1.8 Cr</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 size={15} className="text-[#34d399]" />
                    <span>Udyam MSME active &amp; valid</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 size={15} className="text-[#34d399]" />
                    <span>GST, PAN &amp; ISO ready</span>
                  </li>
                </ul>
                <div className="mt-auto pt-5">
                  <div className="h-2 overflow-hidden rounded-full bg-white/15">
                    <div className="h-full w-[85%] rounded-full bg-[#34d399]" />
                  </div>
                  <div className="mono mt-1.5 text-right text-[11.5px] font-semibold text-[#7ec9b8]">
                    85% Eligibility Match
                  </div>
                </div>
              </div>
            </Reveal>

            <Reveal>
              <div className="flex h-full flex-col rounded-2xl border border-white bg-white p-6 text-[#0b252c] shadow-[0_24px_60px_rgba(0,0,0,0.3)] transition-transform duration-300 lg:-translate-y-4 lg:rotate-1 lg:hover:rotate-0">
                <span className="mono text-[11px] font-semibold uppercase tracking-[0.1em] text-[#08695c]">
                  03 / Team Decision
                </span>
                <h3 className="mt-3 text-[20px] font-bold text-[#08242b]">
                  Ready to proceed
                </h3>
                <p className="mt-2 text-[13.5px] leading-relaxed text-[#4f656c]">
                  All critical criteria verified against source clauses. Start
                  assembling annexures or hold for review.
                </p>

                <div className="mt-auto flex flex-wrap gap-2.5 pt-6">
                  <button
                    type="button"
                    onClick={onRegisterClick}
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-[#08695c] px-4 py-2.5 text-[13.5px] font-semibold text-white transition-colors hover:bg-[#065348]"
                  >
                    Proceed
                    <ArrowUpRight size={14} />
                  </button>
                  <button
                    type="button"
                    onClick={onLoginClick}
                    className="inline-flex items-center justify-center rounded-lg border border-[#cfdadd] bg-[#f4f8f7] px-4 py-2.5 text-[13.5px] font-semibold text-[#08242b] transition-colors hover:bg-[#e5eeed]"
                  >
                    Sign In
                  </button>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      {/* MANIFESTO + 3x2 BENTO WORKFLOW GRID */}
      <section id="workflow" className="bg-[#e4eeec] py-20">
        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <Reveal className="mx-auto max-w-3xl text-center">
            <h2 className="text-[32px] font-bold leading-[1.12] tracking-[-0.025em] text-[#08242b] sm:text-[42px]">
              AI prepares the groundwork.{" "}
              <span className="block text-[#0a6e62]">
                Your team stays in control.
              </span>
            </h2>
            <div className="mx-auto mt-6 flex max-w-xs items-center gap-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#5c7278]">
              <span className="h-px flex-1 bg-[#bfd1cf]" />
              <span>AI × Workflow</span>
              <span className="h-px flex-1 bg-[#bfd1cf]" />
            </div>
          </Reveal>

          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {WORKFLOW_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <Reveal key={card.title}>
                  <div className="flex h-full flex-col rounded-2xl border border-[#c8d8d6] bg-white p-6 shadow-[0_4px_18px_rgba(8,36,43,0.04)] transition-all duration-300 hover:-translate-y-1 hover:border-[#0a6e62]/50 hover:shadow-[0_14px_34px_rgba(8,36,43,0.09)]">
                    <div className="flex items-center justify-between gap-2">
                      <div className="grid h-10 w-10 place-items-center rounded-lg bg-[#08242b] text-[#5ec7b2]">
                        <Icon size={18} />
                      </div>
                      <span className="mono rounded-full bg-[#e6f4f0] px-2.5 py-0.5 text-[11px] font-semibold text-[#08695c]">
                        {card.tag}
                      </span>
                    </div>
                    <div className="mono mt-4 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#64787e]">
                      {card.eyebrow}
                    </div>
                    <h3 className="mt-1 text-[17.5px] font-bold text-[#08242b]">
                      {card.title}
                    </h3>
                    <p className="mt-2 text-[14px] leading-relaxed text-[#4f656c]">
                      {card.desc}
                    </p>
                  </div>
                </Reveal>
              );
            })}
          </div>

          {/* Dedicated EMD & Financial Compliance Strip */}
          <Reveal className="mt-10">
            <div className="flex flex-col items-start justify-between gap-6 rounded-2xl border border-[#b9d4cf] bg-[#d4e5e2] p-6 sm:p-8 lg:flex-row lg:items-center">
              <div className="flex items-start gap-4">
                <div className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-[#08242b] text-[#5ec7b2] shadow-sm">
                  <IndianRupee size={22} />
                </div>
                <div>
                  <h3 className="m-0 text-[19px] font-bold text-[#08242b]">
                    Keep EMD, waivers &amp; compliance in clear view.
                  </h3>
                  <p className="m-0 mt-1 text-[14px] text-[#425960]">
                    Instant checks against Udyam exemptions, EMD caps, and GFR
                    2017 procurement rules.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {["EMD Waivers", "Bank Guarantees", "GFR 2017 Rules"].map(
                  (pill) => (
                    <span
                      key={pill}
                      className="rounded-full border border-[#b5cfc9] bg-white px-3.5 py-1.5 text-[12.5px] font-semibold text-[#08242b] shadow-2xs"
                    >
                      {pill}
                    </span>
                  ),
                )}
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* FAQ Accordion */}
      <section id="faqs" className="border-t border-[#c7d7d5] bg-[#d8e6e4] py-20">
        <div className="mx-auto max-w-4xl px-5 sm:px-8">
          <Reveal className="text-center">
            <span className="mono text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#08695c]">
              FAQs
            </span>
            <h2 className="mt-2 text-[30px] font-bold tracking-[-0.025em] text-[#08242b] sm:text-[36px]">
              Common questions
            </h2>
          </Reveal>

          <div className="mt-10 divide-y divide-[#d4dfe2] overflow-hidden rounded-2xl border border-[#c1d3d0] bg-white shadow-[0_8px_30px_rgba(8,36,43,0.06)]">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q}>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="flex w-full items-center justify-between gap-4 px-6 py-4.5 text-left text-[15px] font-semibold text-[#08242b] transition-colors hover:bg-[#f4f8f7]"
                  >
                    <span>{item.q}</span>
                    <ChevronRight
                      size={17}
                      className={`shrink-0 text-[#08695c] transition-transform duration-200 ${
                        isOpen ? "rotate-90" : ""
                      }`}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-6 pb-5 pr-12 text-[14px] leading-relaxed text-[#4f656c]">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Enterprise Closing CTA + Enhanced Footer */}
      <footer className="relative overflow-hidden bg-[#061c22] text-white">
        <div
          aria-hidden="true"
          className="ti-grid-pattern pointer-events-none absolute inset-0 opacity-35"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 right-10 h-[340px] w-[340px] rounded-full bg-[#0a6e62]/20 blur-3xl"
        />

        {/* Top CTA Band */}
        <div className="relative border-b border-white/10 bg-[#08242b]/80">
          <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-5 py-12 sm:flex-row sm:items-center sm:px-8">
            <div>
              <div className="flex items-center gap-2 text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#5ec7b2]">
                <FileCheck2 size={14} />
                Start preparing faster
              </div>
              <h2 className="mt-2 text-[26px] font-bold tracking-[-0.02em] sm:text-[32px]">
                Ready to bid with confidence?
              </h2>
              <p className="mt-1.5 text-[14.5px] text-[#b4c8cd]">
                Create a free workspace or explore the interactive tender demo
                today.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={onRegisterClick}
                className="inline-flex items-center gap-2 rounded-lg bg-[#0a6e62] px-5 py-2.5 text-[14px] font-semibold text-white shadow-sm transition-colors hover:bg-[#0d8678]"
              >
                Create Workspace
                <ArrowRight size={15} />
              </button>
              <button
                type="button"
                onClick={onLoginClick}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/20 bg-white/6 px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-white/14"
              >
                Sign In
                <ArrowUpRight size={14} />
              </button>
            </div>
          </div>
        </div>

        {/* Main 5-Column Directory */}
        <div className="relative mx-auto max-w-6xl px-5 py-14 sm:px-8">
          <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-[1.45fr_1fr_1fr_1fr_1fr]">
            {/* Brand Column */}
            <div className="max-w-xs">
              <div className="flex items-center gap-2.5">
                <div className="grid h-9 w-9 place-items-center rounded-lg bg-[#0d353e] text-[#5ec7b2] ring-1 ring-inset ring-white/10">
                  <Gavel size={17} />
                </div>
                <div>
                  <div className="text-[16px] font-bold leading-tight text-white">
                    Tender Intelligence
                  </div>
                  <div className="text-[10.5px] font-medium text-[#7ec9b8]">
                    Find · Analyze · Bid &amp; Win
                  </div>
                </div>
              </div>

              <p className="mt-4 text-[13.5px] leading-relaxed text-[#9cb6bc]">
                AI-powered procurement workspace for discovering Indian
                government tenders, checking eligibility, and building compliant
                bid packs.
              </p>

              <div className="mt-5 grid gap-2 text-[13px] text-[#b4c8cd]">
                <a
                  href="mailto:support@tenderintelligence.in"
                  className="inline-flex items-center gap-2 transition-colors hover:text-[#5ec7b2]"
                >
                  <Mail size={14} className="text-[#5ec7b2]" />
                  support@tenderintelligence.in
                </a>
                <div className="inline-flex items-center gap-2">
                  <MapPin size={14} className="text-[#5ec7b2]" />
                  Maharashtra, India
                </div>
                <div className="inline-flex items-center gap-2">
                  <Globe size={14} className="text-[#5ec7b2]" />
                  GeM · CPPP · State Portals
                </div>
              </div>
            </div>

            {/* Platform */}
            <div>
              <h3 className="m-0 text-[12px] font-bold uppercase tracking-[0.12em] text-[#7ec9b8]">
                Platform
              </h3>
              <ul className="mt-4 grid list-none gap-2.5 p-0 text-[13.5px] text-[#b8ced3]">
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    Discover Tenders
                  </a>
                </li>
                <li>
                  <a href="#" className="transition-colors hover:text-white">
                    AI Bid Agent
                  </a>
                </li>
                <li>
                  <a href="#decision" className="transition-colors hover:text-white">
                    Bid / No-Bid Check
                  </a>
                </li>
                <li>
                  <a href="#workflow" className="transition-colors hover:text-white">
                    Workflow &amp; Alerts
                  </a>
                </li>
              </ul>
            </div>

            {/* Solutions */}
            <div>
              <h3 className="m-0 text-[12px] font-bold uppercase tracking-[0.12em] text-[#7ec9b8]">
                Solutions
              </h3>
              <ul className="mt-4 grid list-none gap-2.5 p-0 text-[13.5px] text-[#b8ced3]">
                <li>
                  <a href="#workflow" className="transition-colors hover:text-white">
                    MSMEs &amp; Udyam
                  </a>
                </li>
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    Civil &amp; Infrastructure
                  </a>
                </li>
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    Solar &amp; Energy
                  </a>
                </li>
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    IT &amp; AMC Services
                  </a>
                </li>
              </ul>
            </div>

            {/* Resources */}
            <div>
              <h3 className="m-0 text-[12px] font-bold uppercase tracking-[0.12em] text-[#7ec9b8]">
                Resources
              </h3>
              <ul className="mt-4 grid list-none gap-2.5 p-0 text-[13.5px] text-[#b8ced3]">
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    How It Works
                  </a>
                </li>
                <li>
                  <a href="#faqs" className="transition-colors hover:text-white">
                    FAQs
                  </a>
                </li>
                <li>
                  <a href="#workflow" className="transition-colors hover:text-white">
                    GFR 2017 Compliance
                  </a>
                </li>
                <li>
                  <a href="#discover" className="transition-colors hover:text-white">
                    Live Portal Sync
                  </a>
                </li>
              </ul>
            </div>

            {/* Account */}
            <div>
              <h3 className="m-0 text-[12px] font-bold uppercase tracking-[0.12em] text-[#7ec9b8]">
                Get Started
              </h3>
              <ul className="mt-4 grid list-none gap-2.5 p-0 text-[13.5px] text-[#b8ced3]">
                <li>
                  <button
                    type="button"
                    onClick={onLoginClick}
                    className="transition-colors hover:text-white"
                  >
                    Sign In
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    onClick={onRegisterClick}
                    className="transition-colors hover:text-white"
                  >
                    Create Workspace
                  </button>
                </li>
                <li>
                  <a href="#workflow" className="transition-colors hover:text-white">
                    Features &amp; Workflow
                  </a>
                </li>
                <li>
                  <a
                    href="#"
                    className="inline-flex items-center gap-1 transition-colors hover:text-[#5ec7b2]"
                  >
                    Back to top
                    <ArrowUp size={13} />
                  </a>
                </li>
              </ul>
            </div>
          </div>

          {/* Taxonomy Strip */}
          <div className="mt-12 grid gap-3 border-t border-white/10 pt-7 text-[12.5px] sm:grid-cols-2">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[#8da8ae]">
              <span className="font-semibold text-[#d2e2e5]">Portals:</span>
              <span>GeM</span>
              <span>·</span>
              <span>CPPP</span>
              <span>·</span>
              <span>MahaTenders</span>
              <span>·</span>
              <span>IREPS</span>
              <span>·</span>
              <span>NHAI</span>
              <span>·</span>
              <span>PSU Portals</span>
            </div>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[#8da8ae] sm:justify-end">
              <span className="font-semibold text-[#d2e2e5]">Regions:</span>
              <span>Maharashtra</span>
              <span>·</span>
              <span>Gujarat</span>
              <span>·</span>
              <span>Karnataka</span>
              <span>·</span>
              <span>Delhi NCR</span>
              <span>·</span>
              <span>Tamil Nadu</span>
            </div>
          </div>
        </div>

        {/* Bottom Legal Bar */}
        <div className="relative border-t border-white/10 bg-[#05161b]">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-4 text-[12.5px] text-[#86a1a7] sm:px-8">
            <span>© 2026 Tender Intelligence. All rights reserved.</span>

            <div className="flex flex-wrap items-center gap-5">
              <a href="#faqs" className="transition-colors hover:text-white">
                Privacy
              </a>
              <a href="#faqs" className="transition-colors hover:text-white">
                Terms
              </a>
              <a href="#faqs" className="transition-colors hover:text-white">
                Security
              </a>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11.5px] font-medium text-[#7ec9b8]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#34d399]" />
                Demo &amp; API Ready
              </span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
