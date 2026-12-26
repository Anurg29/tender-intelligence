"use client";

import { AskAiView } from "@/components/modules/tenders/bidder/AskAiView";
import { useTendersContext } from "@/components/modules/tenders/shared/TendersContext";

export default function AskAiPage() {
  const { tenders, categories, org, selectedTender, setSelectedTender } = useTendersContext();

  return (
    <AskAiView
      tenders={tenders}
      categories={categories}
      org={org}
      selectedTenderId={selectedTender?.id ?? ""}
      onSelectTenderId={(id) => setSelectedTender(tenders.find((t) => t.id === id) ?? null)}
    />
  );
}
