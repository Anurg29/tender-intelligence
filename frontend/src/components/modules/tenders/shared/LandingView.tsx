"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  FileCheck2,
  FileUp,
  Gavel,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AiButton, Button } from "@/components/ui";
import { sessionStore } from "@/lib/api/tenders/api-client";
import type { Locale } from "@/i18n";

const PORTALS = ["GeM", "CPPP", "MahaTenders", "IREPS", "NHAI", "DCSEM"];

const FEATURES = [
  {
    icon: Sparkles,
    title: "Hybrid CAG + RAG Ask AI",
    desc: "Ask across departments and uploaded PDFs with page-level citations isolated to your organization.",
    accent: "#6d28d9",
    bg: "#f5f3ff",
  },
  {
    icon: FileUp,
    title: "Instant PDF Eligibility Scan",
    desc: "Drop any NIT or RFP PDF to extract deadlines, EMD, turnover rules, and MSME exemption status.",
    accent: "#0a6e62",
    bg: "#eef7f5",
  },
  {
    icon: Scale,
    title: "Compare Two Tenders",
    desc: "Evaluate EMD, estimated value, and due dates side-by-side or with an interactive Compare Slider.",
    accent: "#0284c7",
    bg: "#f0f9ff",
  },
  {
    icon: FileCheck2,
    title: "Ready Bid Packet Builder",
    desc: "Generate structured compliance checklists matched against your Company Vault before submission.",
    accent: "#d97706",
    bg: "#fffbeb",
  },
];

export function LandingView({ locale }: { locale: Locale }) {
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    const hasSession = Boolean(sessionStore.get());
    setSignedIn(hasSession);
    if (hasSession) {
      router.replace(`/${locale}/tenders`);
    }
  }, [locale, router]);

  const altLocale: Locale = locale === "en" ? "mr" : "en";

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "linear-gradient(180deg, #f7fbfa 0%, #eef5f4 45%, #f8fafc 100%)",
        color: "#08242b",
      }}
    >
      {/* Floating centered pill navbar (Aceternity-inspired) */}
      <header
        style={{
          position: "sticky",
          top: 16,
          zIndex: 40,
          display: "flex",
          justifyContent: "center",
          padding: "0 16px",
        }}
      >
        <nav
          aria-label="Primary"
          style={{
            width: "100%",
            maxWidth: 920,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
            padding: "8px 10px 8px 14px",
            borderRadius: 999,
            background: "rgba(255, 255, 255, 0.88)",
            backdropFilter: "blur(12px)",
            border: "1px solid #d5e5e2",
            boxShadow: "0 10px 30px rgba(8, 36, 43, 0.08)",
          }}
        >
          <Link
            href={`/${locale}`}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 9,
              textDecoration: "none",
              color: "#08242b",
              fontWeight: 700,
              fontSize: 15,
            }}
          >
            <span
              style={{
                width: 30,
                height: 30,
                borderRadius: 9,
                background: "#08242b",
                color: "#5ec7b2",
                display: "grid",
                placeItems: "center",
              }}
            >
              <Gavel size={15} />
            </span>
            <span>Tender Intelligence</span>
          </Link>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 18,
              fontSize: 13.5,
              fontWeight: 600,
              color: "#334e54",
            }}
          >
            <a href="#features" style={{ textDecoration: "none", color: "inherit" }}>
              Features
            </a>
            <a href="#portals" style={{ textDecoration: "none", color: "inherit" }}>
              Portals
            </a>
            <Link href={`/${altLocale}`} style={{ textDecoration: "none", color: "#08695c" }}>
              {locale === "en" ? "मराठी" : "EN"}
            </Link>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {signedIn ? (
              <Link href={`/${locale}/tenders`} style={{ textDecoration: "none" }}>
                <Button variant="primary" size="sm" rightIcon={<ArrowRight size={14} />}>
                  Dashboard
                </Button>
              </Link>
            ) : (
              <>
                <Link href={`/${locale}/login`} style={{ textDecoration: "none" }}>
                  <Button variant="ghost" size="sm">
                    Sign In
                  </Button>
                </Link>
                <Link href={`/${locale}/login?mode=register`} style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="sm">
                    Get Started
                  </Button>
                </Link>
              </>
            )}
          </div>
        </nav>
      </header>

      {/* Hero Section */}
      <section
        className="ti-landing-dot-grid"
        style={{
          position: "relative",
          padding: "76px 20px 64px",
          textAlign: "center",
          overflow: "hidden",
        }}
      >
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            top: -80,
            left: "50%",
            transform: "translateX(-50%)",
            width: 680,
            height: 360,
            borderRadius: "999px",
            background: "radial-gradient(circle, rgba(10,110,98,0.18) 0%, rgba(10,110,98,0) 70%)",
            pointerEvents: "none",
          }}
        />

        <div style={{ position: "relative", maxWidth: 820, margin: "0 auto" }}>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              padding: "5px 14px",
              borderRadius: 999,
              background: "#e6f4f0",
              border: "1px solid #b5ddd4",
              color: "#08695c",
              fontSize: 12.5,
              fontWeight: 700,
              marginBottom: 22,
            }}
          >
            <ShieldCheck size={14} /> Built for Indian MSMEs, Contractors &amp; Enterprises
          </span>

          <h1
            style={{
              margin: 0,
              fontSize: "clamp(2.2rem, 5vw, 3.6rem)",
              lineHeight: 1.08,
              letterSpacing: "-0.03em",
              color: "#08242b",
            }}
          >
            Find, analyze, and{" "}
            <span
              style={{
                display: "inline-block",
                padding: "0 12px 4px",
                borderRadius: 12,
                background: "#0a6e62",
                color: "#ffffff",
              }}
            >
              win tenders
            </span>{" "}
            in minutes
          </h1>

          <p
            style={{
              margin: "22px auto 0",
              maxWidth: 620,
              fontSize: 17,
              lineHeight: 1.6,
              color: "#4b6369",
            }}
          >
            Discover live government tenders across departments, verify PDF eligibility clauses
            against your Company Vault, and compare bids with grounded AI citations.
          </p>

          <div
            style={{
              marginTop: 32,
              display: "flex",
              justifyContent: "center",
              alignItems: "center",
              gap: 12,
              flexWrap: "wrap",
            }}
          >
            <Link href={`/${locale}/login?mode=register`} style={{ textDecoration: "none" }}>
              <AiButton size="lg">Start Free Workspace</AiButton>
            </Link>
            <Link href={`/${locale}/login`} style={{ textDecoration: "none" }}>
              <Button variant="secondary" size="lg" rightIcon={<ArrowRight size={16} />}>
                Sign In to Dashboard
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Portal Trust Strip */}
      <section id="portals" style={{ padding: "24px 20px 10px" }}>
        <div style={{ maxWidth: 960, margin: "0 auto", textAlign: "center" }}>
          <p
            style={{
              margin: "0 0 16px",
              fontSize: 12.5,
              fontWeight: 700,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: "#64748b",
            }}
          >
            Unified Intelligence Across Major Procurement Portals
          </p>
          <div
            style={{
              display: "flex",
              justifyContent: "center",
              flexWrap: "wrap",
              gap: 12,
            }}
          >
            {PORTALS.map((portal) => (
              <span
                key={portal}
                style={{
                  padding: "8px 18px",
                  borderRadius: 12,
                  background: "#ffffff",
                  border: "1px solid #dce7e5",
                  fontSize: 13.5,
                  fontWeight: 700,
                  color: "#0b252c",
                  boxShadow: "0 4px 12px rgba(8, 36, 43, 0.04)",
                }}
              >
                {portal}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Bento Feature Grid */}
      <section id="features" style={{ padding: "56px 20px 72px" }}>
        <div style={{ maxWidth: 1060, margin: "0 auto" }}>
          <div style={{ textAlign: "center", marginBottom: 34 }}>
            <h2
              style={{
                margin: 0,
                fontSize: "clamp(1.6rem, 3vw, 2.2rem)",
                letterSpacing: "-0.02em",
                color: "#08242b",
              }}
            >
              Everything your bidding team needs in one workspace
            </h2>
            <p style={{ margin: "10px 0 0", fontSize: 15, color: "#5c7076" }}>
              Strict organization isolation keeps your tenders, vault profile, and AI answers private.
            </p>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
              gap: 16,
            }}
          >
            {FEATURES.map(({ icon: Icon, title, desc, accent, bg }) => (
              <div
                key={title}
                className="card"
                style={{
                  padding: 22,
                  display: "grid",
                  gap: 12,
                  alignContent: "start",
                  borderTop: `3px solid ${accent}`,
                }}
              >
                <div
                  style={{
                    width: 42,
                    height: 42,
                    borderRadius: 12,
                    background: bg,
                    color: accent,
                    display: "grid",
                    placeItems: "center",
                  }}
                >
                  <Icon size={20} />
                </div>
                <strong style={{ fontSize: 16, color: "#08242b" }}>{title}</strong>
                <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.55, color: "#5c7076" }}>
                  {desc}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer
        style={{
          borderTop: "1px solid #dce7e5",
          background: "#08242b",
          color: "#cbd5e1",
          padding: "22px 20px",
        }}
      >
        <div
          style={{
            maxWidth: 1060,
            margin: "0 auto",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            fontSize: 13,
          }}
        >
          <span>© {new Date().getFullYear()} Tender Intelligence</span>
          <div style={{ display: "flex", gap: 18 }}>
            <Link href={`/${locale}/login`} style={{ color: "#7ec9b8", textDecoration: "none" }}>
              Sign In
            </Link>
            <Link href={`/${locale}/login?mode=register`} style={{ color: "#7ec9b8", textDecoration: "none" }}>
              Register
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
