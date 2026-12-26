"use client";

import { useState } from "react";
import { apiClient } from "@/lib/api/tenders/api-client";

export function useBulkImport(onSuccess: () => Promise<void>) {
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState("");
  const [summary, setSummary] = useState("");

  async function importJson(rawJson: string): Promise<boolean> {
    setError("");
    setSummary("");
    let items: Array<Record<string, unknown>>;
    try {
      const parsed: unknown = JSON.parse(rawJson);
      if (Array.isArray(parsed)) {
        items = parsed as Array<Record<string, unknown>>;
      } else if (
        parsed &&
        typeof parsed === "object" &&
        "items" in parsed &&
        Array.isArray((parsed as { items: unknown }).items)
      ) {
        items = (parsed as { items: Array<Record<string, unknown>> }).items;
      } else {
        setError('JSON must be an array [...] or an object { "items": [...] }.');
        return false;
      }
      if (items.length === 0) {
        setError("Please provide at least one tender item.");
        return false;
      }
    } catch {
      setError("Invalid JSON format. Paste valid JSON and try again.");
      return false;
    }

    setImporting(true);
    try {
      const res = await apiClient.bulkCreateTenders(items);
      setSummary(
        `Bulk import finished: ${res.created} created, ${res.updated} updated, ${res.failed} failed (of ${res.total}).`,
      );
      await onSuccess();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk import failed");
      return false;
    } finally {
      setImporting(false);
    }
  }

  return { importing, error, summary, setError, importJson };
}
