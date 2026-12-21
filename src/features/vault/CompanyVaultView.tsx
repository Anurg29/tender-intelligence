import { FormEvent, useState } from "react";
import { Building2, ChevronDown, Globe, Plus, Trash2, UserCheck } from "lucide-react";
import { apiClient } from "../../lib/api-client";
import { WebsitesSyncView } from "../websites/WebsitesSyncView";
import type {
  CategoryMaster,
  Organization,
  OrganizationTier,
  PastProjectItem,
  User,
  WebsiteLink,
} from "../../types/api";

interface Props {
  user: User;
  org: Organization;
  categories: CategoryMaster[];
  websites: WebsiteLink[];
  onRefreshWebsites: () => Promise<void>;
  onUserSaved: (user: User) => void;
  onOrgSaved: (org: Organization) => void;
}

export function CompanyVaultView({
  user,
  org,
  categories,
  websites,
  onRefreshWebsites,
  onUserSaved,
  onOrgSaved,
}: Props) {
  const [userForm, setUserForm] = useState<User>(user);
  const [orgForm, setOrgForm] = useState<Organization>(org);
  const [savingUser, setSavingUser] = useState(false);
  const [savingOrg, setSavingOrg] = useState(false);
  const [showAdminSync, setShowAdminSync] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  async function savePersonal(e: FormEvent) {
    e.preventDefault();
    setSavingUser(true);
    setMsg("");
    setErr("");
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
    setSavingOrg(true);
    setMsg("");
    setErr("");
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
    const exists = orgForm.business_categories.includes(slug);
    const next = exists
      ? orgForm.business_categories.filter((c) => c !== slug)
      : [...orgForm.business_categories, slug];
    setOrgForm({ ...orgForm, business_categories: next });
  }

  function updateProject(index: number, patch: Partial<PastProjectItem>) {
    const copy = [...orgForm.past_projects];
    copy[index] = { ...copy[index], ...patch };
    setOrgForm({ ...orgForm, past_projects: copy });
  }

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#08242b" }}>
          Company Compliance Vault &amp; Account Settings
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          Fill once to power personalized tender matching, eligibility scoring, and auto-filled PDF /
          DOCX Bid Packets.
        </p>
      </div>

      {err && <div className="notice-banner notice-error">{err}</div>}
      {msg && <div className="notice-banner notice-info">{msg}</div>}

      <form className="card form-grid" onSubmit={saveVault}>
        <div style={{ gridColumn: "1 / -1", display: "flex", alignItems: "center", gap: 8 }}>
          <Building2 size={18} color="#08695c" />
          <h2 style={{ margin: 0, fontSize: 18 }}>Company Vault (MSME &amp; Enterprise Ready)</h2>
        </div>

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
            <option value="partnership">Partnership / LLP</option>
            <option value="enterprise">Large Enterprise (Pvt Ltd / PSU)</option>
          </select>
        </label>

        <label className="field">
          GST Number (GSTIN)
          <input
            className="mono"
            value={orgForm.gst_number ?? ""}
            onChange={(e) => setOrgForm({ ...orgForm, gst_number: e.target.value })}
            placeholder="27AABCS1429B1ZS"
          />
        </label>
        <label className="field">
          PAN Number
          <input
            className="mono"
            value={orgForm.pan_number ?? ""}
            onChange={(e) => setOrgForm({ ...orgForm, pan_number: e.target.value })}
            placeholder="AABCS1429B"
          />
        </label>
        <label className="field">
          Udyam / MSME Number
          <input
            className="mono"
            value={orgForm.udyam_number ?? ""}
            onChange={(e) => setOrgForm({ ...orgForm, udyam_number: e.target.value })}
            placeholder="UDYAM-MH-01-0001234"
          />
        </label>
        <label className="field">
          Annual Turnover (INR)
          <input
            className="mono"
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
            className="mono"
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
        <label className="field full">
          Registered Office Address
          <input
            value={orgForm.registered_address ?? ""}
            onChange={(e) => setOrgForm({ ...orgForm, registered_address: e.target.value })}
            placeholder="MIDC Chinchwad, Pune 411019"
          />
        </label>
        <label className="field full">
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

        <div className="field full">
          <span>Business Sectors (from DB category_master)</span>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 4 }}>
            {categories.map((cat) => {
              const active = orgForm.business_categories.includes(cat.slug);
              return (
                <button
                  key={cat.slug}
                  type="button"
                  onClick={() => toggleCategory(cat.slug)}
                  className={`pill ${active ? "pill-blue" : "pill-slate"}`}
                  style={{ border: active ? "1px solid #0a6e62" : "1px solid #e2e8f0" }}
                >
                  {cat.display_name}
                </button>
              );
            })}
          </div>
        </div>

        <label style={{ display: "flex", alignItems: "center", gap: 8, gridColumn: "1 / -1", fontSize: 13 }}>
          <input
            type="checkbox"
            checked={orgForm.is_msme_registered}
            onChange={(e) => setOrgForm({ ...orgForm, is_msme_registered: e.target.checked })}
          />
          <strong>Registered MSME / Micro-Small Enterprise (eligible for EMD waivers)</strong>
        </label>

        {/* Resume-Style Past Work Orders Repeater */}
        <div className="field full" style={{ borderTop: "1px solid #e2e8f0", paddingTop: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>Past Work Orders &amp; Experience Resume</span>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "5px 10px", fontSize: 12 }}
              onClick={() =>
                setOrgForm({
                  ...orgForm,
                  past_projects: [
                    ...orgForm.past_projects,
                    { title: "", client: "", value_inr: null, year: 2025 },
                  ],
                })
              }
            >
              <Plus size={14} /> Add Work Order
            </button>
          </div>
          <div style={{ display: "grid", gap: 10, marginTop: 8 }}>
            {orgForm.past_projects.map((proj, idx) => (
              <div
                key={idx}
                style={{
                  display: "grid",
                  gridTemplateColumns: "2fr 1.5fr 1fr 0.7fr auto",
                  gap: 8,
                  alignItems: "center",
                }}
              >
                <input
                  required
                  placeholder="Project title"
                  value={proj.title}
                  onChange={(e) => updateProject(idx, { title: e.target.value })}
                />
                <input
                  required
                  placeholder="Client / Dept"
                  value={proj.client}
                  onChange={(e) => updateProject(idx, { client: e.target.value })}
                />
                <input
                  type="number"
                  placeholder="Value INR"
                  value={proj.value_inr ?? ""}
                  onChange={(e) =>
                    updateProject(idx, {
                      value_inr: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                />
                <input
                  type="number"
                  placeholder="Year"
                  value={proj.year ?? ""}
                  onChange={(e) =>
                    updateProject(idx, { year: e.target.value ? Number(e.target.value) : null })
                  }
                />
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() =>
                    setOrgForm({
                      ...orgForm,
                      past_projects: orgForm.past_projects.filter((_, i) => i !== idx),
                    })
                  }
                >
                  <Trash2 size={15} color="#dc2626" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
          <button className="btn btn-primary" disabled={savingOrg} type="submit">
            {savingOrg ? "Saving Vault..." : "Save Company Compliance Vault"}
          </button>
        </div>
      </form>

      <form className="card form-grid" onSubmit={savePersonal}>
        <div style={{ gridColumn: "1 / -1", display: "flex", alignItems: "center", gap: 8 }}>
          <UserCheck size={18} color="#08695c" />
          <h2 style={{ margin: 0, fontSize: 18 }}>Personal Account Details</h2>
        </div>
        <label className="field">
          Full Name
          <input
            required
            value={userForm.full_name}
            onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}
          />
        </label>
        <label className="field">
          Work Email
          <input disabled value={userForm.email} />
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
          <button className="btn btn-secondary" disabled={savingUser} type="submit">
            {savingUser ? "Saving..." : "Save Personal Details"}
          </button>
        </div>
      </form>

      <div className="card" style={{ display: "grid", gap: 14 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <strong style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 15 }}>
              <Globe size={16} color="#475569" /> System Admin: Background 4-Hr Portal URL Sync
            </strong>
            <div style={{ fontSize: 12.5, color: "#64748b", marginTop: 2 }}>
              Optional developer/admin monitor for automated portal polling ({websites.length}{" "}
              configured URLs). Bidders do not need to enter URLs here.
            </div>
          </div>
          <button
            className="btn btn-secondary"
            type="button"
            onClick={() => setShowAdminSync((v) => !v)}
          >
            <ChevronDown size={15} /> {showAdminSync ? "Hide Admin Sync" : "Manage Portal URLs"}
          </button>
        </div>
        {showAdminSync && (
          <WebsitesSyncView websites={websites} onRefresh={onRefreshWebsites} />
        )}
      </div>
    </div>
  );
}
