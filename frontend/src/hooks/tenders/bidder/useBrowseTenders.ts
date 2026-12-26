"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { apiClient, type TenderQueryParams } from "@/lib/api/tenders/api-client";
import type { Tender } from "@/types/tenders/api";

export function useBrowseTenders(
  initialTenders: Tender[],
  searchQuery: string,
  setSearchQuery: (q: string) => void,
) {
  const [allItems, setAllItems] = useState<Tender[]>(initialTenders);
  const [filters, setFilters] = useState<TenderQueryParams>({ limit: 50 });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [serverTotal, setServerTotal] = useState<number | null>(null);
  const [serverTotalPages, setServerTotalPages] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const reqIdRef = useRef(0);

  useEffect(() => {
    setAllItems(initialTenders);
  }, [initialTenders]);

  async function fetchPage(nextFilters: TenderQueryParams, targetPage: number, targetSize: number) {
    const id = ++reqIdRef.current;
    setFilters(nextFilters);
    setPage(targetPage);
    setPageSize(targetSize);
    if (nextFilters.q === undefined && searchQuery.trim()) {
      setSearchQuery("");
    }
    setLoading(true);
    try {
      const res = await apiClient.listTenders({
        ...nextFilters,
        search_term: nextFilters.q,
        page_number: targetPage,
        page: targetPage,
        page_size: targetSize,
      });
      if (id !== reqIdRef.current) return;
      setAllItems(res.items);
      setServerTotal(res.total_count ?? res.total ?? null);
      setServerTotalPages(res.total_pages ?? null);
    } finally {
      if (id === reqIdRef.current) setLoading(false);
    }
  }

  async function applyFilters(next: TenderQueryParams) {
    await fetchPage(next, 1, pageSize);
  }

  async function goToPage(nextPage: number) {
    if (nextPage < 1) return;
    if (serverTotalPages !== null) {
      await fetchPage(filters, Math.min(nextPage, serverTotalPages), pageSize);
    } else {
      const localTotalPages = Math.max(1, Math.ceil(allItems.length / pageSize));
      setPage(Math.min(nextPage, localTotalPages));
    }
  }

  async function changePageSize(nextSize: number) {
    if (serverTotalPages !== null) {
      await fetchPage(filters, 1, nextSize);
    } else {
      setPageSize(nextSize);
      setPage(1);
    }
  }

  useEffect(() => {
    const trimmed = searchQuery.trim() || undefined;
    if (trimmed === filters.q) return;
    const timer = window.setTimeout(() => {
      void fetchPage({ ...filters, q: trimmed, cursor: undefined }, 1, pageSize);
    }, 500);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery]);

  const total = serverTotal ?? allItems.length;
  const totalPages = serverTotalPages ?? Math.max(1, Math.ceil(total / pageSize));

  const items = useMemo(() => {
    if (serverTotalPages !== null) return allItems;
    const start = (page - 1) * pageSize;
    return allItems.slice(start, start + pageSize);
  }, [allItems, page, pageSize, serverTotalPages]);

  return {
    items,
    filters,
    page,
    pageSize,
    total,
    totalPages,
    loading,
    applyFilters,
    goToPage,
    changePageSize,
  };
}
