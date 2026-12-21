import { useEffect, useState } from "react";
import {
  CheckCircle2,
  FileText,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

interface AgentStep {
  id: string;
  code: string;
  title: string;
  cite: string;
  draft: string;
}

const AGENT_STEPS: AgentStep[] = [
  {
    id: "checklist",
    code: "01",
    title: "Tender checklist",
    cite: "NIT · p. 4",
    draft:
      "Extracted 11 mandatory enclosures: GST, PAN, Udyam certificate, 3-year CA turnover, similar work orders, and notarized non-blacklisting undertaking.",
  },
  {
    id: "technical",
    code: "02",
    title: "Technical bid response",
    cite: "Sec 3.2 · p. 14",
    draft:
      "Minimum average turnover requirement is ₹35 Lakh. Matched against Company Vault (₹1.8 Cr audited FY24–26) with 2 qualified municipal road projects.",
  },
  {
    id: "profile",
    code: "03",
    title: "Company profile",
    cite: "Vault · Auto",
    draft:
      "Populated legal entity name, registered Amravati address, authorized signatory details, ISO 9001:2015 certification, and active bank solvency reference.",
  },
  {
    id: "annexures",
    code: "04",
    title: "Annexures & forms",
    cite: "Form A–D · p. 22",
    draft:
      "Prepared Cover Letter, Past Performance Schedule, and MSME Udyam EMD Waiver Declaration (₹1,20,000 waived under GFR 2017 Rule 170).",
  },
  {
    id: "declarations",
    code: "05",
    title: "Compliance declarations",
    cite: "Clause 7.4 · p. 31",
    draft:
      "Verified bid validity (120 days), local content self-declaration, and zero-conflict undertaking. Ready for team review and PDF / DOCX export.",
  },
];

const CHAR_INTERVAL_MS = 22;
const HOLD_AFTER_STEP_MS = 650;

export function LiveBidAgentHero() {
  const [stepIdx, setStepIdx] = useState(0);
  const [charCount, setCharCount] = useState(0);
  const [completed, setCompleted] = useState(false);

  const activeStep = AGENT_STEPS[stepIdx];

  useEffect(() => {
    if (completed) return;

    if (charCount < activeStep.draft.length) {
      const t = window.setTimeout(() => {
        setCharCount((c) => Math.min(c + 3, activeStep.draft.length));
      }, CHAR_INTERVAL_MS);
      return () => window.clearTimeout(t);
    }

    const pause = window.setTimeout(() => {
      if (stepIdx < AGENT_STEPS.length - 1) {
        setStepIdx((s) => s + 1);
        setCharCount(0);
      } else {
        setCompleted(true);
      }
    }, HOLD_AFTER_STEP_MS);

    return () => window.clearTimeout(pause);
  }, [charCount, stepIdx, completed, activeStep.draft.length]);

  function replay() {
    setCompleted(false);
    setStepIdx(0);
    setCharCount(0);
  }

  function jumpToStep(idx: number) {
    setCompleted(false);
    setStepIdx(idx);
    setCharCount(0);
  }

  const draftedCount = completed ? AGENT_STEPS.length : stepIdx;

  return (
    <div className="relative mx-auto w-full max-w-5xl">
      {/* Subtle floating glass badge (top-right) */}
      <div className="ti-float pointer-events-none absolute -right-3 -top-4 z-20 hidden items-center gap-2 rounded-full border border-white/25 bg-[#0d353e]/90 px-3.5 py-1.5 text-[12px] font-semibold text-[#d9f3ec] shadow-xl backdrop-blur-md md:flex">
        <span className="h-2 w-2 rounded-full bg-[#34d399]" />
        Clause citations verified
      </div>

      {/* Main Workspace Frame */}
      <div className="overflow-hidden rounded-2xl border border-white/20 bg-white text-[#0b252c] shadow-[0_32px_90px_rgba(0,0,0,0.42)]">
        {/* Top Input Prompt Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e2eaec] bg-[#f4f8f7] px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d0dcde] bg-white px-3 py-1 font-semibold text-[#08242b] shadow-2xs">
              <FileText size={13} className="text-[#0a6e62]" />
              DEMO-101 · NIT PDF
            </span>
            <span className="font-bold text-[#6e8288]">+</span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d0dcde] bg-white px-3 py-1 font-semibold text-[#08242b] shadow-2xs">
              <ShieldCheck size={13} className="text-[#0a6e62]" />
              Company Vault
            </span>
          </div>

          <div className="flex items-center gap-2 text-[12px] font-semibold text-[#08695c]">
            <Sparkles size={13} />
            <span>Your AI bid agent</span>
          </div>
        </div>

        {/* Prompt line */}
        <div className="border-b border-[#eaf0f1] bg-white px-4 py-2.5 text-[12.5px] text-[#556c73] sm:px-6">
          <span className="font-semibold text-[#08242b]">Prompt:</span>{" "}
          “Prepare our bid pack for Road resurfacing in Amravati using this NIT
          and our Company Vault.”
        </div>

        {/* Body */}
        {completed ? (
          <div className="p-6 sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#dcfce7] px-3 py-1 text-[12px] font-semibold text-[#166534]">
                  <CheckCircle2 size={14} />5 of 5 bid documents drafted
                </span>
                <h3 className="mt-2.5 text-[22px] font-bold tracking-[-0.015em] text-[#08242b]">
                  Your bid draft, assembled.
                </h3>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={replay}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#d0dcde] bg-[#f4f8f7] px-4 py-2 text-[13px] font-semibold text-[#08242b] transition-colors hover:bg-[#e6f0ee]"
                >
                  <RotateCcw size={14} />
                  Replay preparation
                </button>
              </div>
            </div>

            <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {AGENT_STEPS.map((step) => (
                <div
                  key={step.id}
                  className="rounded-xl border border-[#dce6e8] bg-[#f8fbfa] p-3.5 transition-colors hover:border-[#0a6e62]/40"
                >
                  <div className="flex items-center justify-between">
                    <span className="mono text-[11px] font-semibold text-[#64787e]">
                      {step.code}
                    </span>
                    <CheckCircle2 size={14} className="text-[#059669]" />
                  </div>
                  <div className="mt-2 text-[13px] font-bold leading-snug text-[#08242b]">
                    {step.title}
                  </div>
                  <div className="mono mt-1 text-[11px] text-[#08695c]">
                    {step.cite}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="grid lg:grid-cols-[1.25fr_0.75fr]">
            {/* Left Live Draft Editor */}
            <div className="relative flex min-h-[250px] flex-col justify-between border-b border-[#e6edef] bg-white p-5 sm:p-7 lg:border-b-0 lg:border-r">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="mono rounded-md bg-[#08242b] px-2 py-0.5 text-[11.5px] font-semibold text-[#5ec7b2]">
                      {activeStep.code}
                    </span>
                    <h3 className="m-0 text-[16px] font-bold text-[#08242b]">
                      {activeStep.title}
                    </h3>
                  </div>
                  <span className="mono rounded bg-[#e6f4f0] px-2 py-0.5 text-[11px] font-semibold text-[#08695c]">
                    {activeStep.cite}
                  </span>
                </div>

                <div className="mt-5 rounded-xl border border-[#e3ebec] bg-[#fafcfc] p-4 sm:p-5">
                  <p className="m-0 text-[14.5px] leading-[1.7] text-[#1f3b43]">
                    {activeStep.draft.slice(0, charCount)}
                    <span
                      aria-hidden="true"
                      className="ti-cursor ml-0.5 inline-block h-[16px] w-[2px] translate-y-[2px] bg-[#0a6e62]"
                    />
                  </p>
                  <div className="mt-3.5 inline-flex items-center gap-1.5 rounded-full bg-[#0a6e62] px-2.5 py-0.5 text-[11px] font-semibold text-white shadow-xs">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#86efac]" />
                    AI agent drafting…
                  </div>
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between text-[12px] text-[#64787e]">
                <span>Grounded against uploaded PDF clauses</span>
                <button
                  type="button"
                  onClick={replay}
                  className="inline-flex items-center gap-1 font-semibold text-[#08695c] hover:underline"
                >
                  <RotateCcw size={12} />
                  Restart
                </button>
              </div>
            </div>

            {/* Right Bid Pack Progress Queue */}
            <div className="bg-[#f6f9f9] p-5 sm:p-6">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-[0.08em] text-[#5b7076]">
                  Your Bid Pack
                </span>
                <span className="mono rounded-full bg-[#e3efec] px-2 py-0.5 text-[11px] font-semibold text-[#08695c]">
                  {draftedCount}/{AGENT_STEPS.length}
                </span>
              </div>

              <div className="grid gap-2">
                {AGENT_STEPS.map((step, idx) => {
                  const isDone = idx < stepIdx;
                  const isActive = idx === stepIdx;
                  return (
                    <button
                      key={step.id}
                      type="button"
                      onClick={() => jumpToStep(idx)}
                      className={`w-full rounded-lg border px-3 py-2.5 text-left transition-all ${
                        isActive
                          ? "border-[#0a6e62]/50 bg-white shadow-xs"
                          : isDone
                            ? "border-[#cde4dc] bg-[#eff8f5]"
                            : "border-[#e1e8ea] bg-white/70 hover:bg-white"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <span className="mono text-[11px] font-semibold text-[#64787e]">
                            {step.code}
                          </span>
                          <span
                            className={`truncate text-[13px] font-semibold ${
                              isActive || isDone
                                ? "text-[#08242b]"
                                : "text-[#63787e]"
                            }`}
                          >
                            {step.title}
                          </span>
                        </div>

                        {isDone ? (
                          <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold text-[#059669]">
                            <CheckCircle2 size={13} />
                            Drafted
                          </span>
                        ) : isActive ? (
                          <span className="shrink-0 text-[11px] font-semibold text-[#0a6e62]">
                            Preparing…
                          </span>
                        ) : (
                          <span className="shrink-0 text-[11px] font-medium text-[#7f9298]">
                            Queued
                          </span>
                        )}
                      </div>

                      {isActive && (
                        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e3efec]">
                          <div
                            key={step.id}
                            className="ti-progress-fill h-full rounded-full bg-[#0a6e62]"
                          />
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
