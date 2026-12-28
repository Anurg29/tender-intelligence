"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Cpu,
  FileCheck2,
  FileUp,
  Gavel,
  Globe2,
  HeartPulse,
  Lock,
  Scale,
  Search,
  Shield,
  ShieldCheck,
  Sparkles,
  Trash2,
  UtensilsCrossed,
  Wrench,
  Zap,
} from "lucide-react";
import { Button, CompareSlider, StatusItem } from "@/components/ui";
import { sessionStore } from "@/lib/api/tenders/api-client";
import type { Locale } from "@/i18n";

const PixiHero3D = dynamic(
  () => import("@/components/modules/tenders/shared/PixiHero3D").then((m) => m.PixiHero3D),
  { ssr: false },
);

const PORTALS = ["GeM", "CPPP", "MahaTenders", "IREPS", "NHAI", "DCSEM"];

const SEARCH_HINTS = [
  "Search electrical maintenance tenders...",
  "Search solar rooftop or civil works...",
  "Search hospital equipment on GeM...",
  "Search Maharashtra PWD or DCSEM...",
];

const SECTORS = [
  { label: "Civil & Construction", icon: Building2, color: "#0284c7", bg: "#f0f9ff" },
  { label: "Electrical & Solar", icon: Zap, color: "#d97706", bg: "#fffbeb" },
  { label: "IT & Software", icon: Cpu, color: "#4f46e5", bg: "#eef2ff" },
  { label: "Housekeeping", icon: Trash2, color: "#059669", bg: "#ecfdf5" },
  { label: "Security Services", icon: Shield, color: "#0f766e", bg: "#f0fdfa" },
  { label: "Medical & Health", icon: HeartPulse, color: "#e11d48", bg: "#fff1f2" },
  { label: "Catering & Mess", icon: UtensilsCrossed, color: "#ea580c", bg: "#fff7ed" },
  { label: "AMC & Maintenance", icon: Wrench, color: "#475569", bg: "#f1f5f9" },
];

const STEPS = [
  {
    num: "01",
    title: "Search or Upload a PDF",
    desc: "Find tenders by sector, portal, or due date — or drop any NIT/RFP PDF directly.",
  },
  {
    num: "02",
    title: "Check Eligibility & Compare",
    desc: "Verify EMD exemptions, turnover rules, and compare two tenders side-by-side.",
  },
  {
    num: "03",
    title: "Build Your Bid Checklist",
    desc: "Track GST, Udyam, and past-work documents so you never miss a requirement.",
  },
];

export function LandingView({ locale }: { locale: Locale }) {
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [hintIdx, setHintIdx] = useState(0);

  useEffect(() => {
    const hasSession = Boolean(sessionStore.get());
    setSignedIn(hasSession);
    if (hasSession) {
      router.replace(`/${locale}/tenders`);
    }
  }, [locale, router]);

  useEffect(() => {
    const id = window.setInterval(() => {
      setHintIdx((prev) => (prev + 1) % SEARCH_HINTS.length);
    }, 3000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let cancelled = false;
    let cleanup: (() => void) | undefined;
    (async () => {
      try {
        const [{ gsap }, { ScrollTrigger }] = await Promise.all([
          import("gsap"),
          import("gsap/ScrollTrigger"),
        ]);
        if (cancelled || !rootRef.current) return;
        gsap.registerPlugin(ScrollTrigger);

        const mm = gsap.matchMedia();
        mm.add("(prefers-reduced-motion: no-preference)", () => {
          const ctx = gsap.context(() => {
            gsap.fromTo(
              ".ti-hero-anim",
              { y: 18, opacity: 0.01 },
              {
                y: 0,
                opacity: 1,
                duration: 0.65,
                stagger: 0.07,
                ease: "power3.out",
                clearProps: "opacity,transform",
                overwrite: "auto",
              },
            );

            gsap.fromTo(
              ".ti-sector-tile",
              { y: 18, opacity: 0.01 },
              {
                y: 0,
                opacity: 1,
                duration: 0.45,
                stagger: 0.04,
                ease: "power2.out",
                clearProps: "opacity,transform",
                overwrite: "auto",
                scrollTrigger: {
                  trigger: ".ti-sector-grid",
                  start: "top 92%",
                  once: true,
                },
              },
            );

            gsap.fromTo(
              ".ti-bento-tile",
              { y: 22, opacity: 0.01 },
              {
                y: 0,
                opacity: 1,
                duration: 0.55,
                stagger: 0.07,
                ease: "power2.out",
                clearProps: "opacity,transform",
                overwrite: "auto",
                scrollTrigger: {
                  trigger: ".ti-bento-grid",
                  start: "top 92%",
                  once: true,
                },
              },
            );
          }, rootRef);
          return () => ctx.revert();
        });

        cleanup = () => mm.revert();
      } catch {
        // Fallback safely to static layout
      }
    })();

    return () => {
      cancelled = true;
      cleanup?.();
    };
  }, []);

  function goToDiscovery(query?: string) {
    const q = (query ?? searchTerm).trim();
    if (signedIn) {
      router.push(q ? `/${locale}/tenders/browse?q=${encodeURIComponent(q)}` : `/${locale}/tenders/browse`);
    } else {
      router.push(`/${locale}/login?mode=register`);
    }
  }

  function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    goToDiscovery(searchTerm);
  }

  const altLocale: Locale = locale === "en" ? "mr" : "en";

  return (
    <div
      ref={rootRef}
      style={{
        minHeight: "100vh",
        background: "#f6f8f8",
        color: "#0f172a",
      }}
    >
      {/* Floating centered pill navbar */}
      <header
        style={{
          position: "sticky",
          top: 14,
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
            maxWidth: 1020,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
            padding: "8px 10px 8px 14px",
            borderRadius: 999,
            background: "rgba(255, 255, 255, 0.92)",
            backdropFilter: "blur(12px)",
            border: "1px solid #e2e8f0",
            boxShadow: "0 10px 28px rgba(8, 36, 43, 0.08)",
          }}
        >
          <Link
            href={`/${locale}`}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 9,
              textDecoration: "none",
              color: "#0f172a",
              fontWeight: 700,
              fontSize: 15,
            }}
          >
            <span
              style={{
                width: 30,
                height: 30,
                borderRadius: 9,
                background: "#0f172a",
                color: "#60a5fa",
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
              color: "#334155",
            }}
          >
            <a href="#sectors" style={{ textDecoration: "none", color: "inherit" }}>
              Sectors
            </a>
            <a href="#how-it-works" style={{ textDecoration: "none", color: "inherit" }}>
              How It Works
            </a>
            <a href="#features" style={{ textDecoration: "none", color: "inherit" }}>
              Compare &amp; AI
            </a>
            <Link href={`/${altLocale}`} style={{ textDecoration: "none", color: "#2563eb" }}>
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
                    Start Free
                  </Button>
                </Link>
              </>
            )}
          </div>
        </nav>
      </header>

      {/* Unique Animated Dark Hero with Live Tender Search Bar + Interactive 3D Backdrop */}
      <section style={{ padding: "22px 20px 30px" }}>
        <div
          style={{
            position: "relative",
            maxWidth: 1180,
            margin: "0 auto",
            borderRadius: 28,
            background: "linear-gradient(130deg, #0b1120 0%, #172554 54%, #1d4ed8 100%)",
            border: "1px solid rgba(94, 199, 178, 0.25)",
            boxShadow: "0 28px 65px rgba(8, 36, 43, 0.18)",
            padding: "64px 36px 56px",
            overflow: "hidden",
          }}
        >
          <PixiHero3D variant="panel" />
          <div
            aria-hidden="true"
            className="ti-aurora-blob"
            style={{
              position: "absolute",
              right: -80,
              top: -80,
              width: 360,
              height: 360,
              borderRadius: "999px",
              background: "rgba(94, 199, 178, 0.22)",
              filter: "blur(60px)",
              pointerEvents: "none",
            }}
          />

          <div style={{ position: "relative", zIndex: 2, maxWidth: 760, margin: "0 auto", textAlign: "center" }}>
            <span
              className="ti-hero-anim"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 7,
                padding: "5px 14px",
                borderRadius: 999,
                background: "rgba(255, 255, 255, 0.1)",
                border: "1px solid rgba(255, 255, 255, 0.18)",
                color: "#bfdbfe",
                fontSize: 12.5,
                fontWeight: 600,
                marginBottom: 20,
              }}
            >
              <ShieldCheck size={14} /> Built for Indian Business Owners, Contractors &amp; MSMEs
            </span>

            <h1
              className="ti-hero-anim"
              style={{
                margin: 0,
                fontSize: "clamp(2.1rem, 4.4vw, 3.45rem)",
                lineHeight: 1.1,
                letterSpacing: "-0.03em",
                color: "#ffffff",
              }}
            >
              Find the right government tender.
              <br />
              <span style={{ color: "#93c5fd" }}>Bid with confidence.</span>
            </h1>

            <p
              className="ti-hero-anim"
              style={{
                margin: "16px auto 0",
                maxWidth: 580,
                fontSize: 16,
                lineHeight: 1.6,
                color: "#dbeafe",
              }}
            >
              Search tenders across India, check eligibility from any PDF in seconds, and compare
              opportunities before you invest time or EMD.
            </p>

            {/* BidAssist-inspired live search bar */}
            <form
              className="ti-hero-anim"
              onSubmit={handleSearchSubmit}
              style={{
                margin: "28px auto 0",
                maxWidth: 640,
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: 8,
                borderRadius: 16,
                background: "#ffffff",
                boxShadow: "0 18px 42px rgba(4, 19, 23, 0.28)",
              }}
            >
              <Search size={19} color="#64748b" style={{ marginLeft: 10, flexShrink: 0 }} />
              <input
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder={SEARCH_HINTS[hintIdx]}
                aria-label="Search government tenders"
                style={{
                  flex: 1,
                  minWidth: 0,
                  border: 0,
                  outline: "none",
                  background: "transparent",
                  fontSize: 15,
                  color: "#0f172a",
                  padding: "8px 6px",
                }}
              />
              <Button variant="primary" size="md" type="submit" rightIcon={<ArrowRight size={15} />}>
                Search
              </Button>
            </form>

            {/* Quick trending tags */}
            <div
              className="ti-hero-anim"
              style={{
                marginTop: 18,
                display: "flex",
                justifyContent: "center",
                alignItems: "center",
                gap: 8,
                flexWrap: "wrap",
              }}
            >
              <span style={{ fontSize: 12, color: "#93c5fd", fontWeight: 600 }}>Popular:</span>
              {["Electrical", "Civil Works", "Solar", "Housekeeping", "Medical"].map((tag) => (
                <button
                  key={tag}
                  type="button"
                  onClick={() => goToDiscovery(tag)}
                  style={{
                    border: "1px solid rgba(255,255,255,0.22)",
                    background: "rgba(255,255,255,0.08)",
                    color: "#eff6ff",
                    borderRadius: 999,
                    padding: "4px 12px",
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  {tag}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Portal Trust Strip */}
      <section style={{ padding: "12px 20px 26px" }}>
        <div style={{ maxWidth: 1180, margin: "0 auto", textAlign: "center" }}>
          <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.06em" }}>
              Covers major portals:
            </span>
            {PORTALS.map((portal) => (
              <span
                key={portal}
                style={{
                  padding: "6px 14px",
                  borderRadius: 999,
                  background: "#ffffff",
                  border: "1px solid #e2e8f0",
                  fontSize: 12.5,
                  fontWeight: 700,
                  color: "#0f172a",
                }}
              >
                {portal}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Browse by Sector (familiar tender website pattern) */}
      <section id="sectors" style={{ padding: "26px 20px 44px" }}>
        <div style={{ maxWidth: 1180, margin: "0 auto" }}>
          <div style={{ marginBottom: 20 }}>
            <h2 style={{ margin: 0, fontSize: "clamp(1.45rem, 2.6vw, 1.95rem)", letterSpacing: "-0.02em" }}>
              Browse tenders by sector
            </h2>
            <p style={{ margin: "6px 0 0", fontSize: 14.5, color: "#64748b" }}>
              Jump straight to contracts matching your business line.
            </p>
          </div>

          <div
            className="ti-sector-grid"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
              gap: 12,
            }}
          >
            {SECTORS.map(({ label, icon: Icon, color, bg }) => (
              <button
                key={label}
                type="button"
                className="ti-sector-tile"
                onClick={() => goToDiscovery(label)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                  padding: "16px 18px",
                  borderRadius: 16,
                  background: "#ffffff",
                  border: "1px solid #e2e8f0",
                  cursor: "pointer",
                  textAlign: "left",
                  transition: "border-color 180ms ease, transform 180ms ease, box-shadow 180ms ease",
                }}
              >
                <span
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 11,
                    background: bg,
                    color,
                    display: "grid",
                    placeItems: "center",
                    flexShrink: 0,
                  }}
                >
                  <Icon size={19} />
                </span>
                <strong style={{ fontSize: 14, color: "#0f172a" }}>{label}</strong>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 3-Step How It Works */}
      <section id="how-it-works" style={{ padding: "12px 20px 44px" }}>
        <div
          style={{
            maxWidth: 1180,
            margin: "0 auto",
            borderRadius: 24,
            background: "#ffffff",
            border: "1px solid #e2e8f0",
            padding: "34px 28px",
          }}
        >
          <div style={{ marginBottom: 24 }}>
            <h2 style={{ margin: 0, fontSize: "clamp(1.4rem, 2.5vw, 1.85rem)", letterSpacing: "-0.02em" }}>
              How it works
            </h2>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 22 }}>
            {STEPS.map((s) => (
              <div key={s.num} style={{ display: "grid", gap: 8, alignContent: "start" }}>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 800,
                    color: "#2563eb",
                    background: "#eff6ff",
                    width: "fit-content",
                    padding: "3px 10px",
                    borderRadius: 999,
                  }}
                >
                  STEP {s.num}
                </span>
                <strong style={{ fontSize: 16.5, color: "#0f172a" }}>{s.title}</strong>
                <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.55, color: "#64748b" }}>{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Unique Interactive Bento Showcase (Plain Business Copy) */}
      <section id="features" style={{ padding: "10px 20px 72px" }}>
        <div style={{ maxWidth: 1180, margin: "0 auto" }}>
          <div style={{ marginBottom: 24 }}>
            <h2 style={{ margin: 0, fontSize: "clamp(1.45rem, 2.6vw, 1.95rem)", letterSpacing: "-0.02em" }}>
              Faster than traditional tender websites
            </h2>
            <p style={{ margin: "6px 0 0", fontSize: 14.5, color: "#64748b" }}>
              Read less paperwork, compare smarter, and keep every company document private.
            </p>
          </div>

          <div className="ti-bento-grid">
            <div
              className="ti-bento-tile ti-bento-span-2"
              style={{
                background: "linear-gradient(135deg, #0f172a 0%, #1e293b 100%)",
                borderColor: "rgba(94, 199, 178, 0.25)",
                color: "#ffffff",
              }}
            >
              <div>
                <span className="pill" style={{ background: "rgba(124, 58, 237, 0.25)", color: "#e9d5ff", border: "1px solid rgba(167, 139, 250, 0.35)" }}>
                  <Sparkles size={12} style={{ marginRight: 4 }} /> AI Tender Assistant
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 20 }}>Ask questions about any tender PDF</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "#cbd5e1", maxWidth: 520 }}>
                  Check EMD exemptions, turnover rules, and deadlines in seconds with exact page references.
                </p>
              </div>
              <div
                style={{
                  borderRadius: 14,
                  background: "rgba(255, 255, 255, 0.08)",
                  border: "1px solid rgba(255, 255, 255, 0.14)",
                  padding: 15,
                  display: "grid",
                  gap: 8,
                }}
              >
                <div style={{ fontSize: 12.5, color: "#93c5fd", fontWeight: 600 }}>
                  &ldquo;Is MSME exempt from EMD on this electrical tender?&rdquo;
                </div>
                <div style={{ fontSize: 13.5, lineHeight: 1.5, color: "#f8fafc" }}>
                  Yes — Udyam/MSME bidders are exempt from the ₹40,000 EMD under Clause 2.1.
                </div>
                <span className="pill" style={{ width: "fit-content", background: "rgba(10, 110, 98, 0.45)", color: "#93c5fd" }}>
                  Source · Page 4
                </span>
              </div>
            </div>

            <div className="ti-bento-tile">
              <div>
                <span className="pill pill-emerald">
                  <FileUp size={12} style={{ marginRight: 4 }} /> Instant Scan
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 18 }}>Upload &amp; read in seconds</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "#64748b" }}>
                  Works with digital and scanned government PDFs.
                </p>
              </div>
              <div style={{ display: "grid", gap: 8 }}>
                <StatusItem status="loading" label="Reading tender document..." meta="2.1s" />
                <StatusItem status="success" label="Ready for questions" meta="18 clauses" />
              </div>
            </div>

            <div className="ti-bento-tile">
              <div>
                <span className="pill pill-slate">
                  <Lock size={12} style={{ marginRight: 4 }} /> Privacy
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 18 }}>100% company-private</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "#64748b" }}>
                  Your tenders, turnover, and documents stay strictly inside your company account.
                </p>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, padding: 12, borderRadius: 12, background: "#f2fbf8", border: "1px solid #cce7df" }}>
                <ShieldCheck size={22} color="#2563eb" />
                <strong style={{ fontSize: 13 }}>Protected team access</strong>
              </div>
            </div>

            <div className="ti-bento-tile ti-bento-span-2">
              <div>
                <span className="pill pill-blue">
                  <Scale size={12} style={{ marginRight: 4 }} /> Try It Live
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 19 }}>Compare two tenders before bidding</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "#64748b" }}>
                  Drag the slider to compare value, MSME exemption, and deadlines.
                </p>
              </div>
              <CompareSlider
                minHeight={148}
                firstLabel="Tender A · DCSEM"
                secondLabel="Tender B · GeM"
                first={
                  <div style={{ padding: 20, display: "grid", gap: 6 }}>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "#2563eb" }}>DCSEM/NIT/08</span>
                    <strong style={{ fontSize: 15.5 }}>Incubation Centre Renovation</strong>
                    <span style={{ fontSize: 13, color: "#475569", fontWeight: 600 }}>Est. ₹25.69 Cr · MSME Exempt</span>
                  </div>
                }
                second={
                  <div style={{ padding: 20, display: "grid", gap: 6, textAlign: "right" }}>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "#93c5fd" }}>GEM/2026/B/6612044</span>
                    <strong style={{ fontSize: 15.5 }}>Campus Catering &amp; Mess AMC</strong>
                    <span style={{ fontSize: 13, color: "#cbd5e1", fontWeight: 600 }}>Est. ₹18.50 Lakhs · Due 12 Jan</span>
                  </div>
                }
              />
            </div>

            <div className="ti-bento-tile">
              <div>
                <span className="pill pill-amber">
                  <FileCheck2 size={12} style={{ marginRight: 4 }} /> Checklist
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 18 }}>Bid packet ready</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "#64748b" }}>
                  Never forget a mandatory certificate before submitting.
                </p>
              </div>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <CheckCircle2 size={15} color="#2563eb" /> Udyam / MSME Certificate
                </span>
                <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <CheckCircle2 size={15} color="#2563eb" /> GST &amp; PAN Proof
                </span>
              </div>
            </div>

            <div
              className="ti-bento-tile ti-bento-span-2"
              style={{
                background: "linear-gradient(125deg, #eff6ff 0%, #ffffff 100%)",
                borderColor: "#bfdbfe",
                flexDirection: "row",
                alignItems: "center",
                flexWrap: "wrap",
              }}
            >
              <div style={{ maxWidth: 430 }}>
                <span className="pill pill-emerald">
                  <Globe2 size={12} style={{ marginRight: 4 }} /> English &amp; मराठी
                </span>
                <h3 style={{ margin: "12px 0 6px", fontSize: 20 }}>Ready to win your next contract?</h3>
                <p style={{ margin: 0, fontSize: 14, color: "#475569" }}>
                  Create your private company workspace in under 60 seconds.
                </p>
              </div>
              <Link href={`/${locale}/login?mode=register`} style={{ textDecoration: "none" }}>
                <Button variant="primary" size="lg" rightIcon={<ArrowRight size={16} />}>
                  Start Free Workspace
                </Button>
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer style={{ background: "#0f172a", color: "#cbd5e1", padding: "22px 20px" }}>
        <div
          style={{
            maxWidth: 1180,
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
            <Link href={`/${locale}/login`} style={{ color: "#93c5fd", textDecoration: "none" }}>
              Sign In
            </Link>
            <Link href={`/${locale}/login?mode=register`} style={{ color: "#93c5fd", textDecoration: "none" }}>
              Register
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
