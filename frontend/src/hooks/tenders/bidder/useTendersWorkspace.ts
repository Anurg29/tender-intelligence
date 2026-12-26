"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient, ApiError, sessionStore } from "@/lib/api/tenders/api-client";
import type {
  AlertItem,
  CategoryMaster,
  Organization,
  Tender,
  TenderSuggestion,
  TenderSummary,
  User,
  WebsiteLink,
} from "@/types/tenders/api";

export function useTendersWorkspace() {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [categories, setCategories] = useState<CategoryMaster[]>([]);
  const [summary, setSummary] = useState<TenderSummary | null>(null);
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [suggestions, setSuggestions] = useState<TenderSuggestion[]>([]);
  const [websites, setWebsites] = useState<WebsiteLink[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    const sess = sessionStore.get();
    if (!sess) {
      setUser(null);
      setReady(true);
      return;
    }
    setError("");
    try {
      const [u, o, cats, sum, tList, sug, webList, alList] = await Promise.all([
        apiClient.me(),
        apiClient.getOrg(),
        apiClient.listCategories(),
        apiClient.getSummary(),
        apiClient.listTenders({ limit: 50 }),
        apiClient.getSuggestions(),
        apiClient.listWebsites(),
        apiClient.listAlerts(),
      ]);
      setUser(u);
      setOrg(o);
      setCategories(cats);
      setSummary(sum);
      setTenders(tList.items);
      setSuggestions(sug.items);
      setWebsites(webList);
      setAlerts(alList.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessionStore.clear();
        setUser(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load workspace.");
      }
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return {
    ready,
    user,
    org,
    categories,
    summary,
    tenders,
    suggestions,
    websites,
    alerts,
    error,
    setUser,
    setOrg,
    setTenders,
    refresh,
  };
}
