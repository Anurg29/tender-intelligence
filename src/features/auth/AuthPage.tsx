import { FormEvent, useState } from "react";
import { ArrowLeft, Gavel } from "lucide-react";
import { apiClient, sessionStore, type StoredSession } from "../../lib/api-client";

interface Props {
  initialMode: "login" | "register";
  onSuccess: (session: StoredSession) => void;
  onBack: () => void;
}

export function AuthPage({ initialMode, onSuccess, onBack }: Props) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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

        {error && (
          <div className="notice-banner notice-error" style={{ marginBottom: 14 }}>
            {error}
          </div>
        )}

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

          <button className="btn btn-primary" disabled={busy} type="submit" style={{ marginTop: 4 }}>
            {busy ? "Please wait..." : mode === "login" ? "Sign In" : "Register & Launch"}
          </button>
        </form>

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
