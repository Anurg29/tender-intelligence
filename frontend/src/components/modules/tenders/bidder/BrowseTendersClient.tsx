"use client";

import { useRouter } from "next/navigation";
import { TendersDiscoveryView } from "@/components/modules/tenders/bidder/TendersDiscoveryView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";
import { useBrowseTenders } from "@/hooks/tenders";

export function BrowseTendersClient({ locale }: { locale: string }) {
  const router = useRouter();
  const base = `/${locale}/tenders`;
  const {
    user,
    categories,
    suggestions,
    tenders,
    setSelectedTender,
    searchQuery,
    setSearchQuery,
    refresh,
  } = useTendersContext();
  const isAdmin = user?.role?.toLowerCase() === "admin";

  const {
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
  } = useBrowseTenders(tenders, searchQuery, setSearchQuery);

  return (
    <TendersDiscoveryView
      categories={categories}
      tenders={items}
      suggestions={suggestions}
      filters={filters}
      page={page}
      pageSize={pageSize}
      total={total}
      totalPages={totalPages}
      loading={loading}
      isAdmin={isAdmin}
      onFiltersChange={applyFilters}
      onPageChange={goToPage}
      onPageSizeChange={changePageSize}
      onOpenDetail={(t) => {
        setSelectedTender(t);
        router.push(`${base}/${t.id}`);
      }}
      onOpenAskAi={(t) => {
        setSelectedTender(t);
        router.push(`${base}/ask-ai`);
      }}
      onOpenUpload={() => router.push(`${base}/upload`)}
      onCompareSelected={(idA, idB) => router.push(`${base}/compare?a=${idA}&b=${idB}`)}
      onLiveFeedSynced={refresh}
    />
  );
}
