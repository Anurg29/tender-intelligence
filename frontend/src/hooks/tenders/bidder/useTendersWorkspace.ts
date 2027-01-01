"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { apiClient, ApiError, sessionStore } from "@/lib/api/tenders/api-client";
import { queryKeys } from "@/lib/api/tenders/query-keys";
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

const STATIC_STALE_TIME = 5 * 60_000;
const LIST_STALE_TIME = 30_000;

export function useTendersWorkspace() {
  const queryClient = useQueryClient();
  const [hasSession, setHasSession] = useState(false);
  const [checkedSession, setCheckedSession] = useState(false);

  useEffect(() => {
    setHasSession(Boolean(sessionStore.get()));
    setCheckedSession(true);
    const onExpired = () => {
      setHasSession(false);
      queryClient.clear();
    };
    window.addEventListener("tender-intel:session-expired", onExpired);
    return () => window.removeEventListener("tender-intel:session-expired", onExpired);
  }, [queryClient]);

  const meQuery = useQuery({
    queryKey: queryKeys.me,
    queryFn: () => apiClient.me(),
    enabled: hasSession,
    staleTime: STATIC_STALE_TIME,
  });
  const orgQuery = useQuery({
    queryKey: queryKeys.org,
    queryFn: () => apiClient.getOrg(),
    enabled: hasSession,
    staleTime: STATIC_STALE_TIME,
  });
  const categoriesQuery = useQuery({
    queryKey: queryKeys.categories,
    queryFn: () => apiClient.listCategories(),
    enabled: hasSession,
    staleTime: Infinity,
  });
  const summaryQuery = useQuery({
    queryKey: queryKeys.summary,
    queryFn: () => apiClient.getSummary(),
    enabled: hasSession,
    staleTime: LIST_STALE_TIME,
  });
  const tendersQuery = useQuery({
    queryKey: queryKeys.tenders(50),
    queryFn: () => apiClient.listTenders({ limit: 50 }),
    enabled: hasSession,
    staleTime: LIST_STALE_TIME,
  });
  const suggestionsQuery = useQuery({
    queryKey: queryKeys.suggestions,
    queryFn: () => apiClient.getSuggestions(),
    enabled: hasSession,
    staleTime: LIST_STALE_TIME,
  });
  const websitesQuery = useQuery({
    queryKey: queryKeys.websites,
    queryFn: () => apiClient.listWebsites(),
    enabled: hasSession,
    staleTime: LIST_STALE_TIME,
  });
  const alertsQuery = useQuery({
    queryKey: queryKeys.alerts,
    queryFn: () => apiClient.listAlerts(),
    enabled: hasSession,
    staleTime: LIST_STALE_TIME,
  });

  const firstError =
    meQuery.error ||
    orgQuery.error ||
    categoriesQuery.error ||
    summaryQuery.error ||
    tendersQuery.error ||
    suggestionsQuery.error ||
    websitesQuery.error ||
    alertsQuery.error;

  useEffect(() => {
    if (firstError instanceof ApiError && firstError.status === 401) {
      sessionStore.clear();
      setHasSession(false);
      queryClient.clear();
    }
  }, [firstError, queryClient]);

  const setUser: Dispatch<SetStateAction<User | null>> = useCallback(
    (updater) => {
      queryClient.setQueryData<User | undefined>(queryKeys.me, (prev) => {
        const next = typeof updater === "function" ? updater(prev ?? null) : updater;
        return next ?? undefined;
      });
    },
    [queryClient],
  );

  const setOrg: Dispatch<SetStateAction<Organization | null>> = useCallback(
    (updater) => {
      queryClient.setQueryData<Organization | undefined>(queryKeys.org, (prev) => {
        const next = typeof updater === "function" ? updater(prev ?? null) : updater;
        return next ?? undefined;
      });
    },
    [queryClient],
  );

  const setTenders: Dispatch<SetStateAction<Tender[]>> = useCallback(
    (updater) => {
      queryClient.setQueryData<{ items: Tender[]; total?: number } | undefined>(
        queryKeys.tenders(50),
        (prev) => {
          const prevItems = prev?.items ?? [];
          const nextItems = typeof updater === "function" ? updater(prevItems) : updater;
          return prev ? { ...prev, items: nextItems } : { items: nextItems };
        },
      );
    },
    [queryClient],
  );

  const refresh = useCallback(async () => {
    const sess = sessionStore.get();
    if (!sess) {
      setHasSession(false);
      queryClient.clear();
      return;
    }
    setHasSession(true);
    await queryClient.invalidateQueries();
  }, [queryClient]);

  const ready =
    checkedSession &&
    (!hasSession ||
      (!meQuery.isLoading &&
        !orgQuery.isLoading &&
        !summaryQuery.isLoading &&
        !tendersQuery.isLoading));

  const error =
    firstError && !(firstError instanceof ApiError && firstError.status === 401)
      ? firstError instanceof Error
        ? firstError.message
        : "Failed to load workspace."
      : "";

  return {
    ready,
    user: (hasSession ? meQuery.data ?? null : null) as User | null,
    org: (hasSession ? orgQuery.data ?? null : null) as Organization | null,
    categories: (categoriesQuery.data ?? []) as CategoryMaster[],
    summary: (summaryQuery.data ?? null) as TenderSummary | null,
    tenders: (tendersQuery.data?.items ?? []) as Tender[],
    suggestions: (suggestionsQuery.data?.items ?? []) as TenderSuggestion[],
    websites: (websitesQuery.data ?? []) as WebsiteLink[],
    alerts: (alertsQuery.data?.items ?? []) as AlertItem[],
    error,
    setUser,
    setOrg,
    setTenders,
    refresh,
  };
}
