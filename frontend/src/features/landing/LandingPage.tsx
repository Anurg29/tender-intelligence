import {
  BellRing,
  CheckCircle2,
  FileSearch,
  FileText,
  Gavel,
  Search,
  Sparkles,
} from "lucide-react";

interface Props {
  onLoginClick: () => void;
  onRegisterClick: () => void;
}

const PILLARS = [
  {
    icon: Search,
    title: "All-Category Search",
    desc: "Civil, Solar, IT, Medical, Manpower & AMC tenders filtered by state & EMD.",
  },
  {
    icon: FileSearch,
    title: "10k-Page PDF Indexing",
    desc: "Stream giant tender RFPs to Object Storage & hybrid pgvector search.",
  },
  {
    icon: CheckCircle2,
    title: "MSME & Enterprise Check",
    desc: "Instant Udyam EMD waiver detection & Vault eligibility match scoring.",
  },
  {
    icon: FileText,
    title: "Resume-Maker Bid Pack",
    desc: "Extract required document checklists & export filled PDF + Word DOCX.",
  },
  {
    icon: BellRing,
    title: "Live Portal & Corrigendum Sync",
    desc: "Aggregated GeM, CPPP & State tenders with instant amendment & deadline alerts.",
  },
];

export function LandingPage({ onLoginClick, onRegisterClick }: Props) {
  return (
    <div style={{ minHeight: "100vh", background: "linear-gradient(180deg, #eff6ff 0%, #f8fafc 55%)" }}>
      <header className="landing-nav">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className="brand-icon">
            <Gavel size={18} />
          </div>
          <div>
            <strong style={{ fontSize: 18, color: "#0f1e3e" }}>Tender Intelligence</strong>
            <div style={{ fontSize: 11, color: "#64748b" }}>Find · Analyze · Bid &amp; Win</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <button className="btn btn-secondary" onClick={onLoginClick} type="button">
            Login
          </button>
          <button className="btn btn-primary" onClick={onRegisterClick} type="button">
            Get Started Free
          </button>
        </div>
      </header>

      <section className="landing-hero">
        <div>
          <span className="pill pill-blue" style={{ marginBottom: 14 }}>
            <Sparkles size={14} /> Built for MSMEs, Citizens &amp; Enterprises
          </span>
          <h1
            style={{
              fontSize: "clamp(34px, 4.5vw, 52px)",
              lineHeight: 1.08,
              margin: "0 0 18px",
              color: "#0f1e3e",
              letterSpacing: "-0.03em",
            }}
          >
            India&apos;s AI-Powered Tender Intelligence &amp; Bid Maker
          </h1>
          <p style={{ fontSize: 17, lineHeight: 1.6, color: "#475569", margin: "0 0 26px" }}>
            Discover government &amp; PSU tenders across every sector, query 1,000+ page RFPs with
            verifiable page citations, check MSME EMD exemptions, and assemble ready-to-submit PDF
            &amp; Word bid packets in minutes.
          </p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button className="btn btn-primary" onClick={onRegisterClick} type="button">
              Create Workspace
            </button>
            <button className="btn btn-secondary" onClick={onLoginClick} type="button">
              Sign In to Dashboard
            </button>
          </div>
        </div>

        <div className="card" style={{ padding: 24, boxShadow: "0 20px 45px rgba(15,30,62,0.10)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 14 }}>
            <span className="pill pill-emerald">85% Eligibility Match</span>
            <span className="pill pill-blue">MSME EMD Exempt</span>
          </div>
          <h3 style={{ margin: "0 0 8px", color: "#0f1e3e" }}>
            Construction of Smart Infrastructure Phase-II
          </h3>
          <p style={{ margin: "0 0 16px", fontSize: 13, color: "#64748b" }}>
            PWD / Ministry of Road Transport · Estimated ₹50 Cr
          </p>
          <div
            style={{
              background: "#f8fafc",
              border: "1px solid #e2e8f0",
              borderRadius: 10,
              padding: 12,
              marginBottom: 14,
              fontSize: 13,
            }}
          >
            <strong style={{ color: "#1e40af", display: "block", marginBottom: 4 }}>
              AI Verified Answer
            </strong>
            &ldquo;Minimum average annual turnover of ₹50 Lakh certified by CA; registered Udyam
            MSMEs receive 100% EMD waiver.&rdquo;
            <div className="mono" style={{ fontSize: 11, color: "#64748b", marginTop: 6 }}>
              Source: Page 2 · Clause 2.1
            </div>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
            <span style={{ color: "#16a34a", fontWeight: 600 }}>GST, PAN &amp; Udyam Ready</span>
            <span style={{ color: "#1e40af", fontWeight: 600 }}>Export PDF / DOCX →</span>
          </div>
        </div>
      </section>

      <section className="landing-pillars">
        {PILLARS.map((item) => {
          const Icon = item.icon;
          return (
            <div className="card" key={item.title} style={{ padding: 16 }}>
              <div
                style={{
                  width: 38,
                  height: 38,
                  borderRadius: 10,
                  background: "#eff6ff",
                  color: "#1e40af",
                  display: "grid",
                  placeItems: "center",
                  marginBottom: 10,
                }}
              >
                <Icon size={18} />
              </div>
              <h3 style={{ margin: "0 0 6px", fontSize: 15 }}>{item.title}</h3>
              <p style={{ margin: 0, fontSize: 13, color: "#64748b", lineHeight: 1.45 }}>
                {item.desc}
              </p>
            </div>
          );
        })}
      </section>
    </div>
  );
}
