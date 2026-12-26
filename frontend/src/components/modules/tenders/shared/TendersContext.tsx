"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import { useTendersWorkspace } from "@/hooks/tenders";
import type { AnalyzeUploadResult, Tender } from "@/types/tenders/api";

type WorkspaceValue = ReturnType<typeof useTendersWorkspace> & {
  selectedTender: Tender | null;
  setSelectedTender: (tender: Tender | null) => void;
  latestAnalysis: AnalyzeUploadResult | null;
  setLatestAnalysis: (analysis: AnalyzeUploadResult | null) => void;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
};

const TendersContext = createContext<WorkspaceValue | null>(null);

export function TendersProvider({ children }: { children: ReactNode }) {
  const workspace = useTendersWorkspace();
  const [selectedTender, setSelectedTender] = useState<Tender | null>(null);
  const [latestAnalysis, setLatestAnalysis] = useState<AnalyzeUploadResult | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  return (
    <TendersContext.Provider
      value={{
        ...workspace,
        selectedTender,
        setSelectedTender,
        latestAnalysis,
        setLatestAnalysis,
        searchQuery,
        setSearchQuery,
      }}
    >
      {children}
    </TendersContext.Provider>
  );
}

export function useTendersContext(): WorkspaceValue {
  const ctx = useContext(TendersContext);
  if (!ctx) {
    throw new Error("useTendersContext must be used inside TendersProvider");
  }
  return ctx;
}
