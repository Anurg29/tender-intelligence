export type OrganizationTier = "msme" | "partnership" | "enterprise";

export interface User {
  id: string;
  organization_id: string;
  email: string;
  full_name: string;
  phone_number?: string | null;
  job_title?: string | null;
  preferred_language: string;
  notification_preferences: Record<string, boolean>;
  avatar_storage_path?: string | null;
  email_verified_at?: string | null;
  mfa_enabled?: boolean;
  role: string;
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface LoginOtpChallengeResponse {
  status: "otp_required";
  challenge_id: string;
  masked_email: string;
  expires_in_minutes: number;
  message: string;
  dev_otp?: string | null;
}

export type LoginResponse = AuthTokenResponse | LoginOtpChallengeResponse;

export interface PastProjectItem {
  title: string;
  client: string;
  value_inr?: number | null;
  year?: number | null;
}

export interface Organization {
  id: string;
  name: string;
  business_categories: string[];
  preferred_states: string[];
  annual_turnover_inr?: number | null;
  is_msme_registered: boolean;
  max_emd_inr?: number | null;
  organization_tier: OrganizationTier;
  gst_number?: string | null;
  pan_number?: string | null;
  udyam_number?: string | null;
  registered_address?: string | null;
  signatory_name?: string | null;
  signatory_designation?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  registered_city?: string | null;
  registered_state?: string | null;
  registered_postal_code?: string | null;
  registered_country: string;
  website_url?: string | null;
  organization_size?: string | null;
  business_description?: string | null;
  certifications: string[];
  past_projects: PastProjectItem[];
  created_at: string;
  updated_at: string;
}

export interface CategoryMaster {
  id: string;
  slug: string;
  display_name: string;
  description?: string | null;
  keywords: string[];
  is_active: boolean;
  sort_order: number;
}

export interface Tender {
  id: string;
  organization_id: string;
  portal_id?: string | null;
  portal_slug: string;
  category: string;
  location_state?: string | null;
  location_city?: string | null;
  estimated_value_inr?: number | null;
  emd_amount_inr?: number | null;
  is_msme_exempt: boolean;
  title: string;
  issuing_authority?: string | null;
  reference_number: string;
  tender_url: string;
  published_at?: string | null;
  deadline_at?: string | null;
  status: string;
  extra_data: Record<string, unknown>;
  first_seen_at: string;
  last_crawled_at: string;
  created_at: string;
  updated_at: string;
}

export interface TenderListOut {
  items: Tender[];
  page_number?: number;
  page_size?: number | null;
  total_count?: number | null;
  total_pages?: number | null;
  has_previous?: boolean;
  has_next?: boolean;
  next_cursor?: string | null;
  has_more: boolean;
  limit: number;
  page?: number | null;
  total?: number | null;
}

export interface BudgetBracketSummary {
  bracket_key: string;
  label: string;
  total: number;
  msme_exempt_count: number;
}

export interface TenderSummary {
  total_tenders: number;
  open_count: number;
  closed_count: number;
  amended_count: number;
  cancelled_count: number;
  msme_exempt_count: number;
  closing_within_7_days: number;
  latest_crawled_at?: string | null;
  by_portal: Array<{ portal_slug: string; total: number; open_count: number }>;
  by_category: Array<{
    category: string;
    total: number;
    open_count: number;
    msme_exempt_count: number;
  }>;
  by_budget_bracket?: BudgetBracketSummary[];
}

export interface TenderSuggestion {
  tender: Tender;
  score: number;
  reason: string;
}

export interface EligibilityCheckItem {
  code: string;
  label: string;
  status: "matched" | "warning" | "missing";
  detail: string;
  weight: number;
}

export interface TenderEligibility {
  tender_id: string;
  organization_tier: string;
  overall_score: number;
  eligible: boolean;
  summary: string;
  checks: EligibilityCheckItem[];
}

export interface DocumentRecord {
  id: string;
  tender_id: string;
  filename: string;
  mime_type: string;
  sha256: string;
  storage_path: string;
  current_version_id?: string | null;
  chunk_count: number;
  created_at: string;
}

export interface ExtractedRequirement {
  category: string;
  title: string;
  detail: string;
  page_number: number;
  severity: "mandatory" | "advisory" | "risk";
}

export interface DocumentUploadResult {
  document: DocumentRecord;
  pages_parsed: number;
  chunks_indexed: number;
  deduplicated: boolean;
}

export interface FinalizeUploadRequest {
  tender_id: string;
  object_key: string;
  storage_path: string;
  filename: string;
  sha256: string;
  document_category?: string;
  replaces_document_id?: string | null;
  idempotency_key?: string | null;
}

export interface ProcessingJob {
  id: string;
  organization_id: string;
  tender_id?: string | null;
  document_id?: string | null;
  document_version_id?: string | null;
  job_type: string;
  idempotency_key: string;
  job_status: "queued" | "running" | "succeeded" | "failed" | "dead_letter" | string;
  progress_stage: "uploaded" | "parsing" | "chunking" | "embedding" | "indexing" | "completed" | string;
  progress_percent: number;
  attempt_count: number;
  max_attempts: number;
  last_error?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FinalizeUploadResult {
  job: ProcessingJob;
  deduplicated: boolean;
}

export interface AnalyzeUploadResult {
  tender: Tender;
  document: DocumentRecord;
  eligibility: TenderEligibility;
  bid_packet: BidPacket;
  extracted_requirements: ExtractedRequirement[];
  compliance_rules: ComplianceRule[];
  ai_brief?: RagQueryResponse | null;
  pages_parsed: number;
  chunks_indexed: number;
  deduplicated: boolean;
}

export interface RagCitation {
  tender_id: string;
  document_version_id?: string | null;
  page_number: number;
  section_path?: string | null;
  quote: string;
  score: number;
  source_type?: "document" | "tender_record" | "org_profile";
  reference_number?: string | null;
  title?: string | null;
}

export interface ComplianceRule {
  rule_code: string;
  title: string;
  applies: boolean;
  explanation: string;
}

export interface RagQueryResponse {
  status: "answered" | "insufficient_evidence";
  answer: string;
  citations: RagCitation[];
  summary_points?: string[];
  compliance_rules?: ComplianceRule[];
  warnings?: string[];
  provider_used?: string;
  retrieval_mode?: "cag" | "rag" | "hybrid";
  guardrail_flags?: string[];
}

export interface ChecklistItem {
  doc_code: string;
  doc_name: string;
  category: string;
  mandatory: boolean;
  status: string;
  citation_page?: number | null;
  evidence_snippet?: string | null;
  action_hint: string;
}

export interface BidPacket {
  id: string;
  tender_id: string;
  organization_tier: OrganizationTier;
  required_documents: ChecklistItem[];
  generated_sections: {
    cover_letter?: string;
    emd_or_exemption_declaration?: string;
    company_capability_profile?: Record<string, string>;
    past_projects_schedule?: PastProjectItem[];
    non_blacklisting_undertaking?: string;
    custom_notes?: string;
  };
  completeness_score: number;
  status: string;
  updated_at: string;
}

export interface WebsiteLink {
  id: string;
  tender_id?: string | null;
  name: string;
  website_url: string;
  allowed_domains: string[];
  sync_interval_hours: number;
  is_active: boolean;
  last_fetched_at?: string | null;
  next_fetch_at: string;
  last_content_hash?: string | null;
  last_status: string;
  last_error?: string | null;
}

export interface WebsiteSyncResult {
  website_id: string;
  website_url: string;
  status: string;
  content_changed: boolean;
  chunks_indexed: number;
  next_fetch_at: string;
  error?: string | null;
}

export interface AlertItem {
  id: string;
  kind: "deadline" | "sync" | "activity";
  severity: "warning" | "info";
  title: string;
  detail: string;
  tender_id?: string | null;
  created_at: string;
}
