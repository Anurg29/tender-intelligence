"use client";

import { FormEvent, useState } from "react";
import { Building2, Globe, Plus, ShieldCheck, Trash2, UserCheck } from "lucide-react";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { Button } from "@/components/ui";
import { apiClient } from "@/lib/api/tenders/api-client";
import { computeVaultCompleteness } from "@/lib/services/tenders/vault-score";
import {
  validateCompanyVaultForm,
  validateUserProfileForm,
} from "@/lib/services/tenders/validators";
import { WebsitesSyncView } from "@/components/modules/tenders/admin/WebsitesSyncView";
import type {
  CategoryMaster,
  Organization,
  OrganizationTier,
  PastProjectItem,
  User,
  WebsiteLink,
} from "@/types/tenders/api";

interface Props {
  user: User;
  org: Organization;
  categories: CategoryMaster[];
  websites: WebsiteLink[];
  onRefreshWebsites: () => Promise<void>;
  onUserSaved: (user: User) => void;
  onOrgSaved: (org: Organization) => void;
}

type VaultTab = "compliance" | "projects" | "account" | "sync";

export function CompanyVaultView({
  user,
  org,
  categories,
  websites,
  onRefreshWebsites,
  onUserSaved,
  onOrgSaved,
}: Props) {
  const [tab, setTab] = useState<VaultTab>("compliance");
  const [userForm, setUserForm] = useState<User>(user);
  const [orgForm, setOrgForm] = useState<Organization>(org);
  const [savingUser, setSavingUser] = useState(false);
  const [savingOrg, setSavingOrg] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const vaultStats = computeVaultCompleteness(orgForm);
  const ringRadius = 42;
  const ringCirc = 2 * Math.PI * ringRadius;
  const ringDash = (vaultStats.score / 100) * ringCirc;

  async function savePersonal(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    setErr("");
    const profileError = validateUserProfileForm(userForm);
    if (profileError) {
      setErr(profileError);
      return;
    }
    setSavingUser(true);
    try {
      const updated = await apiClient.updateMe({
        full_name: userForm.full_name,
        phone_number: userForm.phone_number,
        job_title: userForm.job_title,
        preferred_language: userForm.preferred_language,
      });
      setUserForm(updated);
      onUserSaved(updated);
      setMsg("Personal account details saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update profile");
    } finally {
      setSavingUser(false);
    }
  }

  async function saveVault(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    setErr("");
    const vaultError = validateCompanyVaultForm(orgForm);
    if (vaultError) {
      setErr(vaultError);
      return;
    }
    setSavingOrg(true);
    try {
      const updated = await apiClient.updateOrg({
        name: orgForm.name,
        organization_tier: orgForm.organization_tier,
        business_categories: orgForm.business_categories,
        preferred_states: orgForm.preferred_states,
        annual_turnover_inr: orgForm.annual_turnover_inr ?? undefined,
        is_msme_registered: orgForm.is_msme_registered,
        max_emd_inr: orgForm.max_emd_inr ?? undefined,
        gst_number: orgForm.gst_number ?? undefined,
        pan_number: orgForm.pan_number ?? undefined,
        udyam_number: orgForm.udyam_number ?? undefined,
        registered_address: orgForm.registered_address ?? undefined,
        registered_city: orgForm.registered_city ?? undefined,
        registered_state: orgForm.registered_state ?? undefined,
        signatory_name: orgForm.signatory_name ?? undefined,
        signatory_designation: orgForm.signatory_designation ?? undefined,
        contact_email: orgForm.contact_email ?? undefined,
        contact_phone: orgForm.contact_phone ?? undefined,
        certifications: orgForm.certifications,
        past_projects: orgForm.past_projects,
      });
      setOrgForm(updated);
      onOrgSaved(updated);
      setMsg("Company Compliance Vault saved — Eligibility & Bid Maker updated.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save Company Vault");
    } finally {
      setSavingOrg(false);
    }
  }

  function toggleCategory(slug: string) {
    setOrgForm((prev) => {
      const has = prev.business_categories.includes(slug);
      return {
        ...prev,
        business_categories: has
          ? prev.business_categories.filter((c) => c !== slug)
          : [...prev.business_categories, slug],
      };
    });
  }

  function updateProject(index: number, patch: Partial<PastProjectItem>) {
    setOrgForm((prev) => ({
      ...prev,
      past_projects: prev.past_projects.map((p, i) => (i === index ? { ...p, ...patch } : p)),
    }));
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader
        icon={<ShieldCheck size={20} />}
        title="Company Compliance Vault"
        subtitle="Manage your compliance details, certifications, and account settings once to power every tender check."
      />

      {err && <div className="notice-banner notice-error">{err}</div>}
      {msg && <div className="notice-banner notice-info">{msg}</div>}

      {/* Top Compliance Score Summary Card (matching reference board) */}
      <div
        className="card"
        style={{
          display: "grid",
          gridTemplateColumns: "auto 1.2fr 1fr",
          gap: 24,
          alignItems: "center",
        }}
      >
        <div style={{ display: "grid", justifyItems: "center", padding: "0 12px" }}>
          <svg width={104} height={104} viewBox="0 0 104 104" aria-label="Vault completeness ring">
            <circle cx={52} cy={52} r={ringRadius} fill="none" stroke="#e6f0ee" strokeWidth={10} />
            <circle
              cx={52}
              cy={52}
              r={ringRadius}
              fill="none"
              stroke={vaultStats.isComplete ? "#2563eb" : "#d97706"}
              strokeWidth={10}
              strokeLinecap="round"
              strokeDasharray={`${ringDash} ${ringCirc - ringDash}`}
              transform="rotate(-90 52 52)"
            />
            <text x={52} y={50} textAnchor="middle" fontSize={20} fontWeight={700} fill="#0f172a">
              {vaultStats.score}%
            </text>
            <text x={52} y={66} textAnchor="middle" fontSize={10} fill="#64748b">
              Complete
            </text>
          </svg>
        </div>

        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "#64748b", textTransform: "uppercase" }}>
            Your Details
          </div>
          <div style={{ fontSize: 16, fontWeight: 700, color: "#0f172a" }}>{orgForm.name}</div>
          <div style={{ display: "flex", gap: 18, flexWrap: "wrap", fontSize: 13, color: "#475569" }}>
            <span>
              GST: <strong className="mono">{orgForm.gst_number || "Not set"}</strong>
            </span>
            <span>
              PAN: <strong className="mono">{orgForm.pan_number || "Not set"}</strong>
            </span>
            <span>
              Udyam: <strong className="mono">{orgForm.udyam_number || "Not set"}</strong>
            </span>
          </div>
        </div>

        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "#64748b", textTransform: "uppercase" }}>
            Certifications
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {orgForm.certifications.length > 0 ? (
              orgForm.certifications.map((cert) => (
                <span key={cert} className="pill pill-emerald">
                  {cert}
                </span>
              ))
            ) : (
              <span style={{ fontSize: 13, color: "#64748b" }}>Add certifications below</span>
            )}
            {orgForm.is_msme_registered && <span className="pill pill-blue">MSME Registered</span>}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="vault-tabs">
        <button
          type="button"
          className={`vault-tab ${tab === "compliance" ? "active" : ""}`}
          onClick={() => setTab("compliance")}
        >
          <Building2 size={14} style={{ display: "inline", marginRight: 6 }} />
          Compliance Details
        </button>
        <button
          type="button"
          className={`vault-tab ${tab === "projects" ? "active" : ""}`}
          onClick={() => setTab("projects")}
        >
          Past Projects ({orgForm.past_projects.length})
        </button>
        <button
          type="button"
          className={`vault-tab ${tab === "account" ? "active" : ""}`}
          onClick={() => setTab("account")}
        >
          <UserCheck size={14} style={{ display: "inline", marginRight: 6 }} />
          My Account
        </button>
        <button
          type="button"
          className={`vault-tab ${tab === "sync" ? "active" : ""}`}
          onClick={() => setTab("sync")}
        >
          <Globe size={14} style={{ display: "inline", marginRight: 6 }} />
          Portal Sync (Advanced)
        </button>
      </div>

      {tab === "compliance" && (
        <form className="card form-grid" onSubmit={saveVault}>
          <label className="field">
            Organization Name *
            <input
              required
              value={orgForm.name}
              onChange={(e) => setOrgForm({ ...orgForm, name: e.target.value })}
            />
          </label>
          <label className="field">
            Organization Track
            <select
              value={orgForm.organization_tier}
              onChange={(e) =>
                setOrgForm({ ...orgForm, organization_tier: e.target.value as OrganizationTier })
              }
            >
              <option value="msme">MSME / Citizen Proprietor</option>
              <option value="enterprise">Large / Enterprise / Partnership</option>
            </select>
          </label>
          <label className="field">
            GST Number (GSTIN)
            <input
              value={orgForm.gst_number ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, gst_number: e.target.value })}
              placeholder="27AABCS1429B1ZS"
            />
          </label>
          <label className="field">
            PAN Number
            <input
              value={orgForm.pan_number ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, pan_number: e.target.value })}
              placeholder="AABCS1429B"
            />
          </label>
          <label className="field">
            Udyam / MSME Number
            <input
              value={orgForm.udyam_number ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, udyam_number: e.target.value })}
              placeholder="UDYAM-MH-01-0001234"
            />
          </label>
          <label className="field">
            Annual Turnover (INR)
            <input
              type="number"
              min={0}
              value={orgForm.annual_turnover_inr ?? ""}
              onChange={(e) =>
                setOrgForm({
                  ...orgForm,
                  annual_turnover_inr: e.target.value ? Number(e.target.value) : null,
                })
              }
              placeholder="10000000"
            />
          </label>
          <label className="field">
            Max Affordable EMD (INR)
            <input
              type="number"
              min={0}
              value={orgForm.max_emd_inr ?? ""}
              onChange={(e) =>
                setOrgForm({
                  ...orgForm,
                  max_emd_inr: e.target.value ? Number(e.target.value) : null,
                })
              }
              placeholder="100000"
            />
          </label>
          <label className="field">
            Preferred States (comma-separated)
            <input
              value={orgForm.preferred_states.join(", ")}
              onChange={(e) =>
                setOrgForm({
                  ...orgForm,
                  preferred_states: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
              placeholder="Maharashtra, Gujarat"
            />
          </label>
          <label className="field">
            Authorized Signatory Name
            <input
              value={orgForm.signatory_name ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, signatory_name: e.target.value })}
            />
          </label>
          <label className="field">
            Signatory Designation
            <input
              value={orgForm.signatory_designation ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, signatory_designation: e.target.value })}
            />
          </label>
          <label className="field" style={{ gridColumn: "1 / -1" }}>
            Registered Office Address
            <input
              value={orgForm.registered_address ?? ""}
              onChange={(e) => setOrgForm({ ...orgForm, registered_address: e.target.value })}
              placeholder="MIDC Chinchwad, Pune 411019"
            />
          </label>
          <label className="field" style={{ gridColumn: "1 / -1" }}>
            Certifications (comma-separated)
            <input
              value={orgForm.certifications.join(", ")}
              onChange={(e) =>
                setOrgForm({
                  ...orgForm,
                  certifications: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
              placeholder="ISO 9001:2015, PWD Class-A"
            />
          </label>

          <div style={{ gridColumn: "1 / -1" }}>
            <strong style={{ fontSize: 13, display: "block", marginBottom: 8 }}>
              Business Sectors
            </strong>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {categories.map((cat) => {
                const selected = orgForm.business_categories.includes(cat.slug);
                return (
                  <button
                    key={cat.slug}
                    type="button"
                    onClick={() => toggleCategory(cat.slug)}
                    className={`pill ${selected ? "pill-emerald" : "pill-slate"}`}
                    style={{
                      padding: "6px 12px",
                      border: `1px solid ${selected ? "#2563eb" : "#cbd5e1"}`,
                    }}
                  >
                    {cat.display_name}
                  </button>
                );
              })}
            </div>
          </div>

          <label style={{ gridColumn: "1 / -1", display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={orgForm.is_msme_registered}
              onChange={(e) => setOrgForm({ ...orgForm, is_msme_registered: e.target.checked })}
            />
            <strong>Registered MSME / Micro-Small Enterprise (eligible for EMD waivers)</strong>
          </label>

          <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
            <Button variant="primary" size="md" loading={savingOrg} type="submit">
              {savingOrg ? "Saving..." : "Save Company Compliance Vault"}
            </Button>
          </div>
        </form>
      )}

      {tab === "projects" && (
        <form className="card" onSubmit={saveVault} style={{ display: "grid", gap: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 15 }}>Past Work Orders &amp; Experience</strong>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "6px 10px", fontSize: 12 }}
              onClick={() =>
                setOrgForm((prev) => ({
                  ...prev,
                  past_projects: [...prev.past_projects, { title: "", client: "", value_inr: 0, year: 2026 }],
                }))
              }
            >
              <Plus size={14} /> Add Work Order
            </button>
          </div>

          <div style={{ display: "grid", gap: 10 }}>
            {orgForm.past_projects.map((proj, idx) => (
              <div
                key={idx}
                style={{
                  display: "grid",
                  gridTemplateColumns: "2fr 1.2fr 1fr 0.7fr auto",
                  gap: 8,
                  alignItems: "center",
                }}
              >
                <input
                  value={proj.title}
                  placeholder="Project title"
                  onChange={(e) => updateProject(idx, { title: e.target.value })}
                  style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "8px 10px" }}
                />
                <input
                  value={proj.client}
                  placeholder="Client / Dept"
                  onChange={(e) => updateProject(idx, { client: e.target.value })}
                  style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "8px 10px" }}
                />
                <input
                  type="number"
                  value={proj.value_inr ?? ""}
                  placeholder="Value INR"
                  onChange={(e) => updateProject(idx, { value_inr: Number(e.target.value) || 0 })}
                  style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "8px 10px" }}
                />
                <input
                  type="number"
                  value={proj.year ?? ""}
                  placeholder="Year"
                  onChange={(e) => updateProject(idx, { year: Number(e.target.value) || 2026 })}
                  style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "8px 10px" }}
                />
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() =>
                    setOrgForm((prev) => ({
                      ...prev,
                      past_projects: prev.past_projects.filter((_, i) => i !== idx),
                    }))
                  }
                >
                  <Trash2 size={15} color="#dc2626" />
                </button>
              </div>
            ))}
            {orgForm.past_projects.length === 0 && (
              <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
                No past work orders added yet. Add completed projects to strengthen generated bid
                packets.
              </p>
            )}
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <Button variant="primary" size="md" loading={savingOrg} type="submit">
              {savingOrg ? "Saving..." : "Save Projects"}
            </Button>
          </div>
        </form>
      )}

      {tab === "account" && (
        <form className="card form-grid" onSubmit={savePersonal}>
          <label className="field">
            Full Name
            <input
              value={userForm.full_name}
              onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}
            />
          </label>
          <label className="field">
            Email (read-only)
            <input value={userForm.email} disabled />
          </label>
          <label className="field">
            Phone Number
            <input
              value={userForm.phone_number ?? ""}
              onChange={(e) => setUserForm({ ...userForm, phone_number: e.target.value })}
            />
          </label>
          <label className="field">
            Job Title
            <input
              value={userForm.job_title ?? ""}
              onChange={(e) => setUserForm({ ...userForm, job_title: e.target.value })}
            />
          </label>
          <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
            <Button variant="primary" size="md" loading={savingUser} type="submit">
              {savingUser ? "Saving..." : "Save Account Profile"}
            </Button>
          </div>
        </form>
      )}

      {tab === "sync" && <WebsitesSyncView websites={websites} onRefresh={onRefreshWebsites} />}
    </div>
  );
}
