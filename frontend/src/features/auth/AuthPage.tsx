import { FormEvent, useEffect, useState } from "react";
import { ArrowLeft, Gavel, MailCheck, ShieldAlert } from "lucide-react";
import {
  ApiError,
  apiClient,
  sessionStore,
  type StoredSession,
} from "../../lib/api-client";
import type { LoginOtpChallengeResponse } from "../../types/api";

interface Props {
  initialMode: "login" | "register";
  sessionExpiredNotice?: boolean;
  onSuccess: (session: StoredSession) => void;
  onBack: () => void;
}

export function AuthPage({
  initialMode,
  sessionExpiredNotice = false,
  onSuccess,
  onBack,
}: Props) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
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
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: 20,
        background: "linear-gradient(135deg, #0f1e3e 0%, #1e3a8a 100%)",
      }}
    >
      <div className="card" style={{ width: "100%", maxWidth: 440, padding: 28 }}>
        <button
          type="button"
          className="btn btn-secondary"
          style={{ padding: "6px 10px", marginBottom: 16 }}
          onClick={onBack}
        >
          <ArrowLeft size={15} /> Back
        </button>

        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 18 }}>
          <div className="brand-icon">
            <Gavel size={18} />
          </div>
          <div>
            <h2 style={{ margin: 0, fontSize: 20 }}>
              {mode === "login" ? "Sign in to Workspace" : "Create Organization Workspace"}
            </h2>
            <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
              Multi-tenant procurement &amp; AI bid compliance platform
            </p>
          </div>
        </div>

        {sessionExpiredNotice && !otpChallenge && (
          <div className="notice-banner" style={{ marginBottom: 14, background: "#fef3c7", color: "#92400e" }}>
            Your session expired. Sign in and verify via email OTP to continue.
          </div>
        )}

        {lockoutSeconds > 0 && (
          <div className="notice-banner notice-error" style={{ marginBottom: 14, display: "flex", gap: 8, alignItems: "center" }}>
            <ShieldAlert size={16} />
            <span>Account locked after 3 failed attempts. Retry in {formatCountdown(lockoutSeconds)}</span>
          </div>
        )}

        {error && lockoutSeconds === 0 && (
          <div className="notice-banner notice-error" style={{ marginBottom: 14 }}>
            {error}
          </div>
        )}

        {otpChallenge ? (
          <form onSubmit={handleVerifyOtp} style={{ display: "grid", gap: 13 }}>
            <div className="notice-banner" style={{ background: "#f0f9ff", color: "#0c4a6e", display: "flex", gap: 8 }}>
              <MailCheck size={17} />
              <div>
                <div style={{ fontWeight: 600 }}>Check {otpChallenge.masked_email}</div>
                <div style={{ fontSize: 12 }}>
                  {infoMessage || `Enter the 6-digit OTP (expires in ${otpChallenge.expires_in_minutes} min).`}
                </div>
              </div>
            </div>
            <label className="field">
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
                style={{ textAlign: "center", fontSize: 20, fontWeight: 700, letterSpacing: "0.35em" }}
              />
            </label>
            <button
              className="btn btn-primary"
              disabled={busy || lockoutSeconds > 0 || otpCode.length !== 6}
              type="submit"
            >
              {busy ? "Verifying..." : "Verify OTP & Sign In"}
            </button>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
              <button
                type="button"
                disabled={busy || resendCooldown > 0 || lockoutSeconds > 0}
                onClick={handleResendOtp}
                style={{ border: 0, background: "none", color: "#1e40af", fontWeight: 600 }}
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
                style={{ border: 0, background: "none", color: "#64748b" }}
              >
                Back to password
              </button>
            </div>
          </form>
        ) : (
        <form onSubmit={handleSubmit} style={{ display: "grid", gap: 13 }}>
          {mode === "register" && (
            <>
              <label className="field">
                Full Name
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Asha Patil"
                />
              </label>
              <label className="field">
                Business / Organization Name
                <input
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="Surya Solar MSME Pvt Ltd"
                />
              </label>
            </>
          )}
          <label className="field">
            Work Email
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@company.in"
            />
          </label>
          <label className="field">
            Password (min 8 chars)
            <input
              required
              minLength={8}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </label>

          <button
            className="btn btn-primary"
            disabled={busy || lockoutSeconds > 0}
            type="submit"
            style={{ marginTop: 4 }}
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

        <div style={{ marginTop: 16, textAlign: "center", fontSize: 13, color: "#64748b" }}>
          {mode === "login" ? (
            <>
              New business?{" "}
              <button
                type="button"
                onClick={() => {
                  setError("");
                  setMode("register");
                }}
                style={{
                  border: 0,
                  background: "none",
                  color: "#1e40af",
                  fontWeight: 600,
                }}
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
                style={{
                  border: 0,
                  background: "none",
                  color: "#1e40af",
                  fontWeight: 600,
                }}
              >
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
