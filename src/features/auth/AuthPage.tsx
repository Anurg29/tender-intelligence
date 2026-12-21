import { FormEvent, useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, Gavel } from "lucide-react";
import { apiClient, sessionStore, type StoredSession } from "../../lib/api-client";

interface Props {
  initialMode: "login" | "register";
  onSuccess: (session: StoredSession) => void;
  onBack: () => void;
}

const HIGHLIGHTS = [
  "Search GeM, CPPP, MahaTenders, IREPS & NHAI",
  "Cited eligibility & MSME EMD checks from PDFs",
  "Export ready-to-submit PDF & Word bid packets",
];

export function AuthPage({ initialMode, onSuccess, onBack }: Props) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setMode(initialMode);
    setError("");
  }, [initialMode]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const resp =
        mode === "login"
          ? await apiClient.login(email.trim(), password)
          : await apiClient.register({
              email: email.trim(),
              password,
              full_name: fullName.trim(),
              organization_name: orgName.trim(),
            });
      const sess: StoredSession = {
        access_token: resp.access_token,
        refresh_token: resp.refresh_token,
        user: resp.user,
      };
      sessionStore.set(sess);
      onSuccess(sess);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen bg-gradient-to-b from-[#dfecea] via-[#e9f1f0] to-[#eef3f3] text-[#0b252c] lg:grid-cols-[0.9fr_1.1fr]">
      {/* Left Brand Panel (matches dashboard sidebar & landing footer) */}
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#08242b] p-10 text-white lg:flex xl:p-14">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-28 -right-24 h-[380px] w-[380px] rounded-full bg-[#0a6e62]/25 blur-3xl"
        />

        <button
          type="button"
          onClick={onBack}
          className="relative z-10 flex w-fit items-center gap-2.5 text-left transition-opacity hover:opacity-90"
        >
          <div className="grid h-10 w-10 place-items-center rounded-lg bg-[#0d353e] text-[#5ec7b2] ring-1 ring-inset ring-white/10">
            <Gavel size={19} />
          </div>
          <div>
            <div className="text-[18px] font-bold leading-tight tracking-[-0.01em] text-white">
              Tender Intelligence
            </div>
            <div className="text-[11px] font-medium text-[#7ec9b8]">
              Find · Analyze · Bid &amp; Win
            </div>
          </div>
        </button>

        <div className="relative z-10 max-w-md">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/8 px-3 py-1 text-[12px] font-semibold text-[#7ec9b8]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#34d399]" />
            AI Procurement for India
          </span>

          <h1 className="mt-5 text-[34px] font-bold leading-[1.12] tracking-[-0.025em] text-white xl:text-[38px]">
            Find the right tenders. Bid with confidence.
          </h1>

          <p className="mt-4 text-[15px] leading-relaxed text-[#b5cbd0]">
            One workspace to discover live tenders, verify eligibility clauses,
            and prepare compliant bids faster.
          </p>

          <ul className="mt-7 grid gap-3 p-0 text-[14px] text-[#d4e3e6]">
            {HIGHLIGHTS.map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <CheckCircle2
                  size={17}
                  className="mt-0.5 shrink-0 text-[#49c5aa]"
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative z-10 border-t border-white/10 pt-5 text-[12.5px] text-[#8ba5ab]">
          Built for Indian MSMEs, Partnerships &amp; Enterprises
        </div>
      </aside>

      {/* Right Form Area */}
      <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-5 sm:p-8 lg:min-h-0">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-[360px] w-[360px] rounded-full bg-[#0a6e62]/10 blur-3xl"
        />

        <div className="relative z-10 w-full max-w-[440px] rounded-2xl border border-[#d0dcde] bg-white p-7 shadow-[0_20px_50px_rgba(8,36,43,0.09)] sm:p-8">
          <button
            type="button"
            onClick={onBack}
            className="mb-5 inline-flex items-center gap-1.5 rounded-lg border border-[#d4dfe2] bg-[#f6f9f9] px-3 py-1.5 text-[13px] font-semibold text-[#1d3c44] transition-colors hover:bg-[#e9f1f0]"
          >
            <ArrowLeft size={14} />
            Back
          </button>

          <div className="mb-5 flex items-center gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-[#08242b] text-[#5ec7b2] shadow-xs">
              <Gavel size={18} />
            </div>
            <div>
              <h2 className="m-0 text-[20px] font-bold tracking-[-0.015em] text-[#08242b]">
                {mode === "login"
                  ? "Sign in to Workspace"
                  : "Create Organization Workspace"}
              </h2>
              <p className="m-0 mt-0.5 text-[13px] text-[#586e74]">
                Multi-tenant procurement &amp; AI bid compliance platform
              </p>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-[#fecaca] bg-[#fee2e2] px-3.5 py-2.5 text-[13.5px] text-[#991b1b]">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="grid gap-3.5">
            {mode === "register" && (
              <>
                <label className="grid gap-1.5 text-[13px] font-semibold text-[#234048]">
                  Full Name
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Asha Patil"
                    className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f6f9f9] px-3.5 text-[14px] font-normal text-[#0b252c] placeholder:text-[#74888e] transition-colors focus:border-[#0a6e62] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0a6e62]/15"
                  />
                </label>
                <label className="grid gap-1.5 text-[13px] font-semibold text-[#234048]">
                  Business / Organization Name
                  <input
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Surya Solar MSME Pvt Ltd"
                    className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f6f9f9] px-3.5 text-[14px] font-normal text-[#0b252c] placeholder:text-[#74888e] transition-colors focus:border-[#0a6e62] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0a6e62]/15"
                  />
                </label>
              </>
            )}

            <label className="grid gap-1.5 text-[13px] font-semibold text-[#234048]">
              Work Email
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@company.in"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f6f9f9] px-3.5 text-[14px] font-normal text-[#0b252c] placeholder:text-[#74888e] transition-colors focus:border-[#0a6e62] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0a6e62]/15"
              />
            </label>

            <label className="grid gap-1.5 text-[13px] font-semibold text-[#234048]">
              {mode === "register" ? "Password (min 8 chars)" : "Password"}
              <input
                required
                minLength={mode === "register" ? 8 : 1}
                type="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f6f9f9] px-3.5 text-[14px] font-normal text-[#0b252c] placeholder:text-[#74888e] transition-colors focus:border-[#0a6e62] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0a6e62]/15"
              />
            </label>

            <button
              disabled={busy}
              type="submit"
              className="mt-1.5 h-11 w-full rounded-lg bg-[#08695c] text-[14.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#065348] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy
                ? "Please wait..."
                : mode === "login"
                  ? "Sign In"
                  : "Register & Launch"}
            </button>
          </form>

          <div className="mt-5 text-center text-[13.5px] text-[#586e74]">
            {mode === "login" ? (
              <>
                New business?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    setMode("register");
                  }}
                  className="font-semibold text-[#08695c] transition-colors hover:text-[#05463d] hover:underline"
                >
                  Create workspace
                </button>
              </>
            ) : (
              <>
                Already registered?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    setMode("login");
                  }}
                  className="font-semibold text-[#08695c] transition-colors hover:text-[#05463d] hover:underline"
                >
                  Sign in
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
