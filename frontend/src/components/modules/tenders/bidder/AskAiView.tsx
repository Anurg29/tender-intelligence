"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Scale,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { AiButton, StatusItem, useElapsedSeconds } from "@/components/ui";
import { PageHeader } from "@/components/modules/tenders/shared/PageHeader";
import { apiClient } from "@/lib/api/tenders/api-client";
import {
  AnswerCardComponent,
  CitationCardComponent,
  RuleNoticeComponent,
  TenderSummaryTableComponent,
  extractTenderTableRows,
} from "@/lib/services/tenders/openui-library";
import type { CategoryMaster, DocumentRecord, Organization, RagQueryResponse, Tender } from "@/types/tenders/api";

interface Props {
  tenders: Tender[];
  categories: CategoryMaster[];
  org: Organization | null;
  selectedTenderId: string;
  onSelectTenderId: (id: string) => void;
}

const SAMPLE_QUESTIONS = [
  "Which open electrical tenders can my company apply for?",
  "What is the EMD amount and does MSME exemption apply?",
  "List the mandatory documents and eligibility criteria.",
];

export function AskAiView({
  tenders,
  categories,
  org,
  selectedTenderId,
  onSelectTenderId,
}: Props) {
  const [question, setQuestion] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [portalFilter, setPortalFilter] = useState("");
  const [includeVault, setIncludeVault] = useState(true);
  const [busy, setBusy] = useState(false);
  const [lastDuration, setLastDuration] = useState(0);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RagQueryResponse | null>(null);
  const elapsed = useElapsedSeconds(busy);
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [selectedDocVersionId, setSelectedDocVersionId] = useState("");

  const availablePortals = useMemo(
    () => Array.from(new Set(tenders.map((t) => t.portal_slug))).sort(),
    [tenders],
  );

  const visibleTenders = useMemo(
    () =>
      tenders.filter((t) => {
        if (categoryFilter && t.category !== categoryFilter) return false;
        if (portalFilter && t.portal_slug !== portalFilter) return false;
        return true;
      }),
    [tenders, categoryFilter, portalFilter],
  );

  useEffect(() => {
    setSelectedDocVersionId("");
    setDocs([]);
    if (!selectedTenderId) return;
    let active = true;
    setLoadingDocs(true);
    apiClient
      .listDocuments(selectedTenderId)
      .then((list) => {
        if (active) setDocs(list);
      })
      .catch(() => {
        if (active) setDocs([]);
      })
      .finally(() => {
        if (active) setLoadingDocs(false);
      });
    return () => {
      active = false;
    };
  }, [selectedTenderId]);

  async function ask(qText: string) {
    const trimmed = qText.trim();
    if (trimmed.length < 3) {
      setError("Please enter at least 3 characters for your question.");
      return;
    }
    const startedAt = Date.now();
    setQuestion(qText);
    setBusy(true);
    setError("");
    try {
      const res = await apiClient.queryRag({
        tender_id: selectedTenderId || null,
        category: categoryFilter || null,
        portal_slug: portalFilter || null,
        include_org_profile: includeVault,
        question: trimmed,
        document_version_ids: selectedDocVersionId ? [selectedDocVersionId] : undefined,
        max_citations: 6,
      });
      setLastDuration((Date.now() - startedAt) / 1000);
      setResult(res);
    } catch (e) {
      setLastDuration((Date.now() - startedAt) / 1000);
      setError(e instanceof Error ? e.message : "Could not retrieve an answer right now.");
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(question);
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader
        icon={<Sparkles size={20} />}
        title="Ask AI About Your Tenders"
        subtitle="Ask questions across any department in your organization — answers stay strictly inside your workspace."
      />

      {/* Filter Card matching Nano Banana mockup */}
      <div className="card" style={{ display: "grid", gap: 14 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 12,
            alignItems: "end",
          }}
        >
          <label className="field">
            Department / Sector
            <select
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                onSelectTenderId("");
              }}
            >
              <option value="">All Sectors</option>
              {categories.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.display_name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Authority / Portal
            <select
              value={portalFilter}
              onChange={(e) => {
                setPortalFilter(e.target.value);
                onSelectTenderId("");
              }}
            >
              <option value="">All Portals</option>
              {availablePortals.map((slug) => (
                <option key={slug} value={slug}>
                  {slug.toUpperCase()}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Specific Tender (optional)
            <select value={selectedTenderId} onChange={(e) => onSelectTenderId(e.target.value)}>
              <option value="">All My Tenders ({visibleTenders.length})</option>
              {visibleTenders.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} ({t.reference_number})
                </option>
              ))}
            </select>
          </label>

          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              fontSize: 13,
              fontWeight: 600,
              color: "#0b252c",
              paddingBottom: 10,
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={includeVault}
              onChange={(e) => setIncludeVault(e.target.checked)}
            />
            Include my Company Vault
          </label>
        </div>

        {selectedTenderId && !loadingDocs && docs.some((d) => d.current_version_id) && (
          <label className="field">
            Specific Uploaded PDF (optional)
            <select
              value={selectedDocVersionId}
              onChange={(e) => setSelectedDocVersionId(e.target.value)}
            >
              <option value="">All uploaded PDFs on this tender ({docs.length})</option>
              {docs
                .filter((d) => d.current_version_id)
                .map((d) => (
                  <option key={d.id} value={d.current_version_id ?? ""}>
                    {d.filename} ({d.chunk_count} sections)
                  </option>
                ))}
            </select>
          </label>
        )}

        {selectedTenderId && !loadingDocs && docs.length === 0 && (
          <div className="notice-banner" style={{ background: "#fffbeb", borderColor: "#fde68a", color: "#92400e" }}>
            No PDF document is attached to this tender yet. Upload its NIT/RFP PDF in the tender&apos;s{" "}
            <strong>Documents</strong> tab for page-cited answers.
          </div>
        )}
      </div>

      {/* Prompt suggestion chips */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {SAMPLE_QUESTIONS.map((sq) => (
          <button
            key={sq}
            type="button"
            className="btn btn-secondary"
            style={{ fontSize: 12.5, padding: "7px 12px", borderRadius: 999 }}
            onClick={() => void ask(sq)}
          >
            {sq}
          </button>
        ))}
      </div>

      {/* Ask input bar */}
      <form className="card" onSubmit={onSubmit} style={{ padding: 12, display: "flex", gap: 10, alignItems: "center" }}>
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          minLength={3}
          placeholder="Ask about turnover, EMD, deadlines, or documents across your tenders..."
          style={{
            flex: 1,
            border: "1px solid transparent",
            outline: "none",
            padding: "8px 10px",
            fontSize: 14,
          }}
        />
        <AiButton type="submit" size="md" loading={busy}>
          {busy ? "Analyzing" : "Ask Agent"}
        </AiButton>
      </form>

      {busy && (
        <StatusItem
          status="loading"
          label={
            elapsed < 1.5
              ? "Checking org context (CAG)..."
              : elapsed < 4
                ? "Searching tenders & PDFs (RAG)..."
                : "Generating grounded answer..."
          }
          meta={`${elapsed.toFixed(1)}s`}
        />
      )}

      {!busy && error && (
        <StatusItem
          status="error"
          label={error}
          meta={lastDuration > 0 ? `${lastDuration.toFixed(1)}s` : undefined}
        />
      )}

      {!busy && !error && result && (
        <StatusItem
          status="success"
          label="Answered"
          meta={`${(result.retrieval_mode ?? "hybrid").toUpperCase()} · ${result.citations.length} source${result.citations.length === 1 ? "" : "s"}${lastDuration > 0 ? ` · ${lastDuration.toFixed(1)}s` : ""}`}
        />
      )}

      {result && (
        <div className="split-dashboard">
          <div style={{ display: "grid", gap: 16 }}>
            <AnswerCardComponent.component
              props={{
                answer: result.answer,
                status: result.status,
                retrievalMode: result.retrieval_mode,
                citationCount: result.citations.length,
                summaryPoints: result.summary_points ?? [],
                orgName: org?.name ?? "your workspace",
              }}
              renderNode={() => null}
            />

            {extractTenderTableRows(result.citations).length > 1 && (
              <TenderSummaryTableComponent.component
                props={{ rows: extractTenderTableRows(result.citations) }}
                renderNode={() => null}
              />
            )}

            {result.guardrail_flags && result.guardrail_flags.length > 0 && (
              <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "#b45309" }}>
                <ShieldAlert size={13} /> Safety checks: {result.guardrail_flags.join(", ")}
              </div>
            )}

            {result.compliance_rules && result.compliance_rules.length > 0 && (
              <div className="card">
                <strong style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 10 }}>
                  <Scale size={16} color="#08695c" /> Applicable Procurement Rules
                </strong>
                <div style={{ display: "grid", gap: 10 }}>
                  {result.compliance_rules.map((rule) => (
                    <RuleNoticeComponent.component
                      key={rule.rule_code}
                      props={{
                        ruleCode: rule.rule_code,
                        title: rule.title,
                        explanation: rule.explanation,
                      }}
                      renderNode={() => null}
                    />
                  ))}
                </div>
              </div>
            )}

            {result.warnings && result.warnings.length > 0 && (
              <div className="card" style={{ background: "#fffbeb", borderColor: "#fde68a" }}>
                <strong style={{ display: "flex", alignItems: "center", gap: 6, color: "#92400e" }}>
                  <AlertTriangle size={16} /> Warnings
                </strong>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 13, color: "#78350f" }}>
                  {result.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="card" style={{ alignSelf: "start" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <strong>Sources Used</strong>
              <span className="pill pill-slate">{result.citations.length} citation(s)</span>
            </div>
            <div style={{ display: "grid", gap: 10 }}>
              {result.citations.map((cit, i) => (
                <CitationCardComponent.component
                  key={i}
                  props={{
                    sourceType: cit.source_type ?? "document",
                    pageNumber: cit.page_number,
                    referenceNumber: cit.reference_number,
                    title: cit.title,
                    sectionPath: cit.section_path,
                    quote: cit.quote,
                  }}
                  renderNode={() => null}
                />
              ))}
              {!result.citations.length && (
                <p style={{ margin: 0, fontSize: 13, color: "#5c7076" }}>
                  No PDF citations matched this question yet. Upload a tender PDF for page-level
                  answers.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
