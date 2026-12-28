"use client";

import dynamic from "next/dynamic";
import { FormEvent, useEffect, useState } from "react";

const PixiHero3D = dynamic(
  () => import("@/components/modules/tenders/shared/PixiHero3D").then((m) => m.PixiHero3D),
  { ssr: false },
);
import { ArrowLeft, CheckCircle2, Gavel, MailCheck, ShieldAlert } from "lucide-react";
import {
  ApiError,
  apiClient,
  sessionStore,
  type StoredSession,
} from "@/lib/api/tenders/api-client";
import {
  validateEmail,
  validateFullName,
  validatePassword,
} from "@/lib/services/tenders/validators";
import type { LoginOtpChallengeResponse } from "@/types/tenders/api";

interface Props {
  initialMode: "login" | "register";
  sessionExpiredNotice?: boolean;
  onSuccess: (session: StoredSession) => void;
  onBack: () => void;
}

const HIGHLIGHTS = [
  "Search GeM, CPPP, MahaTenders, IREPS & NHAI",
  "Cited eligibility & MSME EMD checks from PDFs",
  "Export ready-to-submit PDF & Word bid packets",
];

export function AuthPage({
  initialMode,
  sessionExpiredNotice = false,
  onSuccess,
  onBack,
}: Props) {
  const [mode, setMode] = useState<"login" | "register" | "forgot" | "reset">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otpChallenge, setOtpChallenge] = useState<LoginOtpChallengeResponse | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [lockoutSeconds, setLockoutSeconds] = useState(0);
  const [infoMessage, setInfoMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setMode(initialMode);
    setOtpChallenge(null);
    setOtpCode("");
    setError("");
  }, [initialMode]);

  useEffect(() => {
    if (resendCooldown <= 0 && lockoutSeconds <= 0) return;
    const id = window.setInterval(() => {
      setResendCooldown((prev) => (prev > 0 ? prev - 1 : 0));
      setLockoutSeconds((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [resendCooldown, lockoutSeconds]);

  function formatCountdown(totalSec: number): string {
    const mins = Math.floor(totalSec / 60);
    const secs = totalSec % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function handleAuthError(err: unknown): void {
    if (err instanceof ApiError && err.status === 423) {
      setLockoutSeconds(err.retryAfterSeconds ?? 900);
    } else if (err instanceof ApiError && err.status === 429 && err.retryAfterSeconds) {
      setResendCooldown(err.retryAfterSeconds);
    }
    setError(err instanceof Error ? err.message : "Authentication failed");
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (lockoutSeconds > 0) return;
    setError("");
    setInfoMessage("");
    const emailErr = validateEmail(email);
    if (emailErr) {
      setError(emailErr);
      return;
    }
    if (mode === "register") {
      const nameErr = validateFullName(fullName, "Full name");
      if (nameErr) {
        setError(nameErr);
        return;
      }
      if (orgName.trim().length < 2) {
        setError("Organization name must be at least 2 characters.");
        return;
      }
      const pwErr = validatePassword(password, { minLength: 8 });
      if (pwErr) {
        setError(pwErr);
        return;
      }
    }
    setBusy(true);
    try {
      if (mode === "login") {
        const resp = await apiClient.login(email.trim(), password);
        if ("challenge_id" in resp) {
          setOtpChallenge(resp);
          setOtpCode(resp.dev_otp ?? "");
          setResendCooldown(30);
          setInfoMessage(resp.message);
          return;
        }
        const sess: StoredSession = {
          access_token: resp.access_token,
          refresh_token: resp.refresh_token,
          user: resp.user,
        };
        sessionStore.set(sess);
        onSuccess(sess);
      } else {
        const resp = await apiClient.register({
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
      }
    } catch (err) {
      handleAuthError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    if (!otpChallenge || lockoutSeconds > 0) return;
    setError("");
    setBusy(true);
    try {
      const resp = await apiClient.verifyOtp(
        otpChallenge.challenge_id,
        otpCode.trim(),
      );
      const sess: StoredSession = {
        access_token: resp.access_token,
        refresh_token: resp.refresh_token,
        user: resp.user,
      };
      sessionStore.set(sess);
      onSuccess(sess);
    } catch (err) {
      handleAuthError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleForgotPassword(e: FormEvent) {
    e.preventDefault();
    setError("");
    setInfoMessage("");
    setBusy(true);
    try {
      const resp = await apiClient.forgotPassword(email.trim());
      setInfoMessage(resp.message);
      if (resp.reset_token) {
        setResetToken(resp.reset_token);
      }
      setMode("reset");
    } catch (err) {
      handleAuthError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleResetPassword(e: FormEvent) {
    e.preventDefault();
    setError("");
    setInfoMessage("");
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const resp = await apiClient.resetPassword(resetToken.trim(), newPassword);
      setPassword("");
      setResetToken("");
      setNewPassword("");
      setConfirmPassword("");
      setMode("login");
      setInfoMessage(resp.message);
    } catch (err) {
      handleAuthError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleResendOtp() {
    if (!otpChallenge || resendCooldown > 0 || lockoutSeconds > 0) return;
    setError("");
    setBusy(true);
    try {
      const next = await apiClient.resendOtp(otpChallenge.challenge_id);
      setOtpChallenge(next);
      setOtpCode(next.dev_otp ?? "");
      setResendCooldown(30);
      setInfoMessage(next.message);
    } catch (err) {
      handleAuthError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen bg-gradient-to-b from-[#e2e8f0] via-[#e9f1f0] to-[#eef3f3] text-[#0f172a] lg:grid-cols-[0.9fr_1.1fr]">
      {/* Left Brand Panel (matches dashboard sidebar & landing footer) */}
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#0f172a] p-10 text-white lg:flex xl:p-14">
        <PixiHero3D variant="panel" />
        <div
          aria-hidden="true"
          className="ti-aurora-blob pointer-events-none absolute -bottom-28 -right-24 h-[380px] w-[380px] rounded-full bg-[#2563eb]/30 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="ti-aurora-blob pointer-events-none absolute -left-24 top-20 h-[280px] w-[280px] rounded-full bg-[#60a5fa]/20 blur-3xl"
          style={{ animationDelay: "-4s" }}
        />

        <button
          type="button"
          onClick={onBack}
          className="relative z-10 flex w-fit items-center gap-2.5 text-left transition-opacity hover:opacity-90"
        >
          <div className="grid h-10 w-10 place-items-center rounded-lg bg-[#1e293b] text-[#60a5fa] ring-1 ring-inset ring-white/10">
            <Gavel size={19} />
          </div>
          <div>
            <div className="text-[18px] font-bold leading-tight tracking-[-0.01em] text-white">
              Tender Intelligence
            </div>
            <div className="text-[11px] font-medium text-[#93c5fd]">
              Find · Analyze · Bid &amp; Win
            </div>
          </div>
        </button>

        <div className="relative z-10 max-w-md">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/8 px-3 py-1 text-[12px] font-semibold text-[#93c5fd]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#34d399]" />
            AI Procurement for India
          </span>

          <h1 className="mt-5 text-[34px] font-bold leading-[1.12] tracking-[-0.025em] text-white xl:text-[38px]">
            Find the right tenders. Bid with confidence.
          </h1>

          <p className="mt-4 text-[15px] leading-relaxed text-[#cbd5e1]">
            One workspace to discover live tenders, verify eligibility clauses,
            and prepare compliant bids faster.
          </p>

          <ul className="mt-7 grid gap-3 p-0 text-[14px] text-[#d4e3e6]">
            {HIGHLIGHTS.map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <CheckCircle2
                  size={17}
                  className="mt-0.5 shrink-0 text-[#3b82f6]"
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
          className="pointer-events-none absolute -right-24 -top-24 h-[360px] w-[360px] rounded-full bg-[#2563eb]/10 blur-3xl"
        />

        <div
          key={otpChallenge ? "otp" : mode}
          className="ti-auth-card-enter relative z-10 w-full max-w-[440px] rounded-2xl border border-[#d0dcde] bg-white p-7 shadow-[0_20px_50px_rgba(8,36,43,0.09)] sm:p-8"
        >
          <button
            type="button"
            onClick={onBack}
            className="mb-5 inline-flex items-center gap-1.5 rounded-lg border border-[#d4dfe2] bg-[#f8fafc] px-3 py-1.5 text-[13px] font-semibold text-[#1e293b] transition-colors hover:bg-[#e9f1f0]"
          >
            <ArrowLeft size={14} />
            Back
          </button>

          <div className="mb-5 flex items-center gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-[#0f172a] text-[#60a5fa] shadow-xs">
              <Gavel size={18} />
            </div>
            <div>
              <h2 className="m-0 text-[20px] font-bold tracking-[-0.015em] text-[#0f172a]">
                {mode === "login"
                  ? "Sign in to Workspace"
                  : mode === "register"
                    ? "Create Organization Workspace"
                    : mode === "forgot"
                      ? "Reset Your Password"
                      : "Set New Password"}
              </h2>
              <p className="m-0 mt-0.5 text-[13px] text-[#64748b]">
                Multi-tenant procurement &amp; AI bid compliance platform
              </p>
            </div>
          </div>

          {sessionExpiredNotice && !otpChallenge && (
            <div className="mb-4 rounded-lg border border-[#fde68a] bg-[#fef3c7] px-3.5 py-2.5 text-[13px] text-[#92400e]">
              Your session expired. Sign in and verify via email OTP to continue.
            </div>
          )}

          {lockoutSeconds > 0 && (
            <div className="mb-4 flex items-center gap-2 rounded-lg border border-[#fecaca] bg-[#fee2e2] px-3.5 py-2.5 text-[13.5px] font-semibold text-[#991b1b]">
              <ShieldAlert size={16} className="shrink-0" />
              <span>Account locked after 3 failed attempts. Retry in {formatCountdown(lockoutSeconds)}</span>
            </div>
          )}

          {error && lockoutSeconds === 0 && (
            <div className="mb-4 rounded-lg border border-[#fecaca] bg-[#fee2e2] px-3.5 py-2.5 text-[13.5px] text-[#991b1b]">
              {error}
            </div>
          )}

          {infoMessage && !otpChallenge && (
            <div className="mb-4 rounded-lg border border-[#a7f3d0] bg-[#ecfdf5] px-3.5 py-2.5 text-[13.5px] text-[#065f46]">
              {infoMessage}
            </div>
          )}

          {otpChallenge ? (
            <form onSubmit={handleVerifyOtp} className="grid gap-3.5">
              <div className="flex items-start gap-2.5 rounded-lg border border-[#bae6fd] bg-[#f0f9ff] px-3.5 py-3 text-[13px] text-[#0c4a6e]">
                <MailCheck size={17} className="mt-0.5 shrink-0" />
                <div>
                  <div className="font-semibold">Check {otpChallenge.masked_email}</div>
                  <div className="mt-0.5 text-[12.5px]">
                    {infoMessage || `Enter the 6-digit OTP (expires in ${otpChallenge.expires_in_minutes} min).`}
                  </div>
                </div>
              </div>

              <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
                6-Digit Email OTP
                <input
                  required
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  autoFocus
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  placeholder="123456"
                  className="h-12 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-center text-[20px] font-bold tracking-[0.4em] text-[#0f172a] placeholder:text-[#74888e] focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
                />
              </label>

              <button
                disabled={busy || lockoutSeconds > 0 || otpCode.length !== 6}
                type="submit"
                className="mt-1 h-11 w-full rounded-lg bg-[#2563eb] text-[14.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#1d4ed8] disabled:cursor-not-allowed disabled:opacity-60"
              >
                {busy ? "Verifying..." : "Verify OTP & Sign In"}
              </button>

              <div className="flex items-center justify-between text-[13px] text-[#64748b]">
                <button
                  type="button"
                  disabled={busy || resendCooldown > 0 || lockoutSeconds > 0}
                  onClick={handleResendOtp}
                  className="font-semibold text-[#2563eb] hover:underline disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {resendCooldown > 0 ? `Resend OTP in ${resendCooldown}s` : "Resend OTP"}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setOtpChallenge(null);
                    setOtpCode("");
                    setError("");
                  }}
                  className="font-medium text-[#64748b] hover:underline"
                >
                  Back to password
                </button>
              </div>
            </form>
          ) : mode === "forgot" ? (
          <form onSubmit={handleForgotPassword} className="grid gap-3.5">
            <p className="m-0 text-[13px] text-[#64748b]">
              Enter your registered work email to generate a single-use password reset token.
            </p>
            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              Work Email
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@company.in"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>
            <button
              disabled={busy}
              type="submit"
              className="mt-1 h-11 w-full rounded-lg bg-[#2563eb] text-[14.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#1d4ed8] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? "Requesting..." : "Request Reset Token"}
            </button>
          </form>
          ) : mode === "reset" ? (
          <form onSubmit={handleResetPassword} className="grid gap-3.5">
            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              Reset Token
              <input
                required
                minLength={16}
                value={resetToken}
                onChange={(e) => setResetToken(e.target.value)}
                placeholder="Paste your password reset token"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[13px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>
            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              New Password (min 8 chars)
              <input
                required
                minLength={8}
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="••••••••"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>
            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              Confirm New Password
              <input
                required
                minLength={8}
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>
            <button
              disabled={busy}
              type="submit"
              className="mt-1 h-11 w-full rounded-lg bg-[#2563eb] text-[14.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#1d4ed8] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? "Updating..." : "Update Password"}
            </button>
          </form>
          ) : (
          <form onSubmit={handleSubmit} className="grid gap-3.5">
            {mode === "register" && (
              <>
                <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
                  Full Name
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Asha Patil"
                    className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
                  />
                </label>
                <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
                  Business / Organization Name
                  <input
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Surya Solar MSME Pvt Ltd"
                    className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
                  />
                </label>
              </>
            )}

            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              Work Email
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@company.in"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>

            <label className="grid gap-1.5 text-[13px] font-semibold text-[#334155]">
              <span className="flex items-center justify-between">
                <span>{mode === "register" ? "Password (min 8 chars)" : "Password"}</span>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => {
                      setError("");
                      setInfoMessage("");
                      setMode("forgot");
                    }}
                    className="text-[12.5px] font-semibold text-[#2563eb] transition-colors hover:text-[#1e40af] hover:underline"
                  >
                    Forgot password?
                  </button>
                )}
              </span>
              <input
                required
                minLength={mode === "register" ? 8 : 1}
                type="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="h-11 w-full rounded-lg border border-[#cfdadd] bg-[#f8fafc] px-3.5 text-[14px] font-normal text-[#0f172a] placeholder:text-[#74888e] transition-colors focus:border-[#2563eb] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563eb]/15"
              />
            </label>

            <button
              disabled={busy || lockoutSeconds > 0}
              type="submit"
              className="mt-1.5 h-11 w-full rounded-lg bg-[#2563eb] text-[14.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#1d4ed8] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {lockoutSeconds > 0
                ? `Locked (${formatCountdown(lockoutSeconds)})`
                : busy
                  ? "Please wait..."
                  : mode === "login"
                    ? "Continue with Email OTP"
                    : "Register & Launch"}
            </button>
          </form>
          )}

          <div className="mt-5 text-center text-[13.5px] text-[#64748b]">
            {mode === "login" ? (
              <>
                New business?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    setInfoMessage("");
                    setMode("register");
                  }}
                  className="font-semibold text-[#2563eb] transition-colors hover:text-[#1e40af] hover:underline"
                >
                  Create workspace
                </button>
              </>
            ) : mode === "register" ? (
              <>
                Already registered?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    setInfoMessage("");
                    setMode("login");
                  }}
                  className="font-semibold text-[#2563eb] transition-colors hover:text-[#1e40af] hover:underline"
                >
                  Sign in
                </button>
              </>
            ) : (
              <>
                Remembered your password?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    setInfoMessage("");
                    setMode("login");
                  }}
                  className="font-semibold text-[#2563eb] transition-colors hover:text-[#1e40af] hover:underline"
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
