"use client";

import { FormEvent, useState } from "react";
import { Globe, Plus, RefreshCw } from "lucide-react";
import { apiClient } from "@/lib/api/tenders/api-client";
import { formatShortDate } from "@/lib/services/tenders/formatters";
import type { WebsiteLink } from "@/types/tenders/api";

interface Props {
  websites: WebsiteLink[];
  onRefresh: () => Promise<void>;
}

export function WebsitesSyncView({ websites, onRefresh }: Props) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [intervalHours, setIntervalHours] = useState("4");
  const [saving, setSaving] = useState(false);
  const [syncingId, setSyncingId] = useState("");
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  async function handleStore(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setErr("");
    setNotice("");
    try {
      await apiClient.storeWebsite({
        name: name.trim(),
        website_url: url.trim(),
        sync_interval_hours: Number(intervalHours) || 4,
      });
      setName("");
      setUrl("");
      setNotice("URL saved to database website_links queue for 4-hour background indexing.");
      await onRefresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save website URL");
    } finally {
      setSaving(false);
    }
  }

  async function handleSyncNow(id: string) {
    setSyncingId(id);
    setErr("");
    setNotice("");
    try {
      const res = await apiClient.syncWebsiteNow(id);
      setNotice(
        res.content_changed
          ? `Content changed — swapped is_current index (${res.chunks_indexed} chunks).`
          : `Unchanged — next fetch scheduled for ${formatShortDate(res.next_fetch_at)}.`,
      );
      await onRefresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Sync failed");
    } finally {
      setSyncingId("");
    }
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div>
        <h1 style={{ margin: 0, fontSize: 24, color: "#08242b" }}>
          4-Hour Website URL Sync &amp; Atomic Index Swap
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>
          URLs stored in <span className="mono">website_links</span> are polled every 4 hours. When
          corrigenda change page text, <span className="mono">is_current</span> flips atomically.
        </p>
      </div>

      {err && <div className="notice-banner notice-error">{err}</div>}
      {notice && <div className="notice-banner notice-info">{notice}</div>}

      <form className="card form-grid" onSubmit={handleStore}>
        <h3 style={{ gridColumn: "1 / -1", margin: 0 }}>Store Portal or RFP URL in Database</h3>
        <label className="field">
          Title / Tender Name *
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="MahaTenders Solar RFP"
          />
        </label>
        <label className="field">
          Website / PDF URL *
          <input
            required
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://mahatenders.gov.in/tender/123"
          />
        </label>
        <label className="field">
          Sync Interval (Hours)
          <input
            type="number"
            min={1}
            max={168}
            value={intervalHours}
            onChange={(e) => setIntervalHours(e.target.value)}
          />
        </label>
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "flex-end" }}>
          <button className="btn btn-primary" disabled={saving} type="submit">
            <Plus size={15} /> {saving ? "Saving..." : "Store URL in DB"}
          </button>
        </div>
      </form>

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ padding: "14px 18px", borderBottom: "1px solid #e2e8f0" }}>
          <strong>Tracked URLs ({websites.length})</strong>
        </div>
        <div style={{ display: "grid" }}>
          {websites.map((w) => (
            <div
              key={w.id}
              style={{
                padding: 16,
                borderBottom: "1px solid #f1f5f9",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                flexWrap: "wrap",
              }}
            >
              <div>
                <strong style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <Globe size={15} color="#08695c" /> {w.name}
                </strong>
                <div className="mono" style={{ fontSize: 12, color: "#64748b", marginTop: 3 }}>
                  {w.website_url}
                </div>
                <div style={{ fontSize: 12, color: "#475569", marginTop: 4 }}>
                  Interval: Every {w.sync_interval_hours}h · Next fetch:{" "}
                  {formatShortDate(w.next_fetch_at)}
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span
                  className={`pill ${
                    w.last_status === "failed"
                      ? "pill-red"
                      : w.last_status === "updated"
                        ? "pill-emerald"
                        : "pill-slate"
                  }`}
                >
                  {w.last_status}
                </span>
                <button
                  className="btn btn-secondary"
                  type="button"
                  disabled={syncingId === w.id}
                  onClick={() => handleSyncNow(w.id)}
                >
                  <RefreshCw size={14} /> {syncingId === w.id ? "Syncing..." : "Sync Now"}
                </button>
              </div>
            </div>
          ))}
          {!websites.length && (
            <div style={{ padding: 24, textAlign: "center", color: "#64748b" }}>
              No website URLs stored yet. Add one above to enable automated 4-hour monitoring.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
