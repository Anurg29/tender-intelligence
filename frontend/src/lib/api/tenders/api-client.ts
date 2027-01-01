import type {
  AlertItem,
  AuthTokenResponse,
  BidPacket,
  CategoryMaster,
  DocumentRecord,
  DocumentUploadResult,
  FinalizeUploadRequest,
  FinalizeUploadResult,
  LoginOtpChallengeResponse,
  LoginResponse,
  Organization,
  OrganizationTier,
  ProcessingJob,
  RagQueryResponse,
  Tender,
  TenderEligibility,
  TenderListOut,
  TenderSuggestion,
  TenderSummary,
  User,
  WebsiteLink,
  WebsiteSyncResult,
} from "@/types/tenders/api";

const STORAGE_KEY = "tender_intel.session";
const API_BASE_URL = "/api/backend";

export interface StoredSession {
  user: User;
  access_token?: string;
  refresh_token?: string;
}

export const sessionStore = {
  get(): StoredSession | null {
    if (typeof window === "undefined") return null;
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw) as StoredSession;
      return parsed?.user ? { user: parsed.user } : null;
    } catch {
      return null;
    }
  },
  set(data: StoredSession): void {
    if (typeof window === "undefined") return;
    // Never persist JWTs or refresh tokens in localStorage; the BFF proxy keeps them in HttpOnly cookies.
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ user: data.user }));
  },
  clear(): void {
    if (typeof window === "undefined") return;
    window.localStorage.removeItem(STORAGE_KEY);
  },
};

export class ApiError extends Error {
  status: number;
  retryAfterSeconds?: number;

  constructor(message: string, status: number, retryAfterSeconds?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

const AUTH_NO_REFRESH_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/verify-otp",
  "/auth/resend-otp",
  "/auth/forgot-password",
  "/auth/reset-password",
]);

function notifySessionExpired(): void {
  sessionStore.clear();
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("tender-intel:session-expired"));
  }
}

let refreshPromise: Promise<StoredSession | null> | null = null;

async function refreshSession(refreshToken: string): Promise<StoredSession | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const refreshRes = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!refreshRes.ok) {
          notifySessionExpired();
          return null;
        }
        const next = (await refreshRes.json()) as AuthTokenResponse;
        const stored: StoredSession = {
          access_token: next.access_token,
          refresh_token: next.refresh_token,
          user: next.user,
        };
        sessionStore.set(stored);
        return stored;
      } catch {
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      const messages = body.detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            const loc = Array.isArray((item as { loc?: unknown }).loc)
              ? (item as { loc: unknown[] }).loc.filter((part) => part !== "body").join(".")
              : "";
            const msg = String((item as { msg: unknown }).msg);
            return loc ? `${loc}: ${msg}` : msg;
          }
          return typeof item === "string" ? item : JSON.stringify(item);
        })
        .filter(Boolean);
      if (messages.length > 0) return messages.join(" | ");
    }
    if (body.detail) return JSON.stringify(body.detail);
  } catch {
    // Fallback to HTTP status text
  }
  return `Request failed (${res.status})`;
}

export async function rawFetch(
  path: string,
  init: RequestInit = {},
  _allowRefresh = true,
  timeoutMs = 60_000,
): Promise<Response> {
  const current = sessionStore.get();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const skipAuth = AUTH_NO_REFRESH_PATHS.has(path) || path === "/auth/logout";

  const controller = new AbortController();
  const callerSignal = init.signal;
  const onAbort = () => controller.abort();
  if (callerSignal) {
    if (callerSignal.aborted) {
      controller.abort();
    } else {
      callerSignal.addEventListener("abort", onAbort, { once: true });
    }
  }
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
      signal: controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        "Request timed out. The deployed API may be waking up or still processing the document — please try again.",
        408,
      );
    }
    throw new ApiError(
      "Could not reach the API server. Please verify the deployed backend is running.",
      0,
    );
  } finally {
    window.clearTimeout(timer);
    if (callerSignal) callerSignal.removeEventListener("abort", onAbort);
  }

  // Automatic token refresh is handled server-side inside /api/backend using HttpOnly cookies.
  if (res.status === 401 && !skipAuth && current?.user) {
    notifySessionExpired();
  }
  return res;
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs?: number,
): Promise<T> {
  const res = await rawFetch(path, init, true, timeoutMs);
  if (!res.ok) {
    const rawRetry = res.headers.get("Retry-After");
    const retryAfter = rawRetry && Number.isFinite(Number(rawRetry)) ? Number(rawRetry) : undefined;
    throw new ApiError(await parseError(res), res.status, retryAfter);
  }
  return (await res.json()) as T;
}

export interface TenderQueryParams {
  category?: string;
  portal_slug?: string;
  location_state?: string;
  search_term?: string;
  q?: string;
  msme_exempt?: boolean;
  max_emd?: number;
  max_emd_inr?: number;
  deadline_from?: string;
  deadline_to?: string;
  sort?: "recent" | "closing_soon";
  sort_by?: string;
  sort_order?: "asc" | "desc";
  status?: string;
  cursor?: string;
  limit?: number;
  page?: number;
  page_number?: number;
  page_size?: number;
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== "") sp.set(k, String(v));
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const apiClient = {
  // Auth
  login: (email: string, password: string) =>
    request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  verifyOtp: (challenge_id: string, otp_code: string) =>
    request<AuthTokenResponse>("/auth/verify-otp", {
      method: "POST",
      body: JSON.stringify({ challenge_id, otp_code }),
    }),
  resendOtp: (challenge_id: string) =>
    request<LoginOtpChallengeResponse>("/auth/resend-otp", {
      method: "POST",
      body: JSON.stringify({ challenge_id }),
    }),
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name?: string;
  }) =>
    request<AuthTokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  forgotPassword: (email: string) =>
    request<{
      status: string;
      message: string;
      reset_token?: string | null;
      expires_in_minutes: number;
    }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  resetPassword: (token: string, new_password: string) =>
    request<{ status: string; message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),
  me: () => request<User>("/auth/me"),
  updateMe: (body: Partial<User>) =>
    request<User>("/auth/me", { method: "PATCH", body: JSON.stringify(body) }),

  // Categories & Organizations (Vault)
  listCategories: () => request<CategoryMaster[]>("/categories"),
  createCategory: (body: {
    slug: string;
    display_name: string;
    description?: string;
    keywords: string[];
  }) => request<CategoryMaster>("/categories", { method: "POST", body: JSON.stringify(body) }),
  getOrg: () => request<Organization>("/organizations/me"),
  updateOrg: (body: Partial<Organization>) =>
    request<Organization>("/organizations/me", { method: "PATCH", body: JSON.stringify(body) }),

  // Tenders, Discovery, Eligibility & Summary
  listTenders: (params: TenderQueryParams = {}) =>
    request<TenderListOut>(`/tenders${buildQuery({ ...params })}`),
  getTender: (id: string) => request<Tender>(`/tenders/${id}`),
  createTender: (body: {
    portal_slug: string;
    category?: string;
    location_state?: string;
    location_city?: string;
    estimated_value_inr?: number;
    emd_amount_inr?: number;
    is_msme_exempt?: boolean;
    title: string;
    issuing_authority?: string;
    reference_number?: string;
    tender_url: string;
    deadline_at?: string;
    status?: "open" | "closed" | "cancelled" | "amended" | "unknown";
    extra_data?: Record<string, unknown>;
  }) => request<Tender>("/tenders", { method: "POST", body: JSON.stringify(body) }),
  bulkCreateTenders: (items: Array<Record<string, unknown>>) =>
    request<{
      total: number;
      created: number;
      updated: number;
      failed: number;
      items: Tender[];
      errors: Array<{ index: number; reference_number?: string | null; error: string }>;
    }>("/tenders/bulk", { method: "POST", body: JSON.stringify({ items }) }),
  getSummary: () => request<TenderSummary>("/tenders/summary"),
  getSuggestions: () => request<{ items: TenderSuggestion[] }>("/tenders/suggestions"),
  getEligibility: (tenderId: string) =>
    request<TenderEligibility>(`/tenders/${tenderId}/eligibility`),
  getTenderRequirements: (tenderId: string) =>
    request<{ tender_id: string; items: import("@/types/tenders/api").ExtractedRequirement[] }>(
      `/tenders/${tenderId}/requirements`,
    ),
  syncLivePortals: () =>
    request<{ crawled_portals: number; feed_count: number; created: number; updated: number }>(
      "/tenders/sync-live-portals",
      { method: "POST" },
    ),
  recordActivity: (tenderId: string, action: "viewed" | "saved" | "dismissed") =>
    request<{ status: string }>(`/tenders/${tenderId}/activity`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),

  // Documents (10k-page streaming upload & download)
  listDocuments: (tenderId?: string) =>
    request<DocumentRecord[]>(`/documents${buildQuery({ tender_id: tenderId })}`),
  uploadPdf: (tenderId: string, file: File) => {
    const fd = new FormData();
    fd.append("tender_id", tenderId);
    fd.append("file", file);
    return request<DocumentUploadResult>(
      "/documents/upload",
      { method: "POST", body: fd },
      180_000,
    );
  },
  finalizeUpload: (payload: FinalizeUploadRequest) =>
    request<FinalizeUploadResult>("/documents/finalize", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDocumentJob: (jobId: string) =>
    request<ProcessingJob>(`/documents/jobs/${jobId}`),
  analyzeUploadPdf: (
    file: File,
    opts?: { customTitle?: string; organizationTier?: OrganizationTier },
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts?.customTitle?.trim()) fd.append("custom_title", opts.customTitle.trim());
    if (opts?.organizationTier) fd.append("organization_tier", opts.organizationTier);
    return request<import("@/types/tenders/api").AnalyzeUploadResult>(
      "/documents/analyze-upload",
      {
        method: "POST",
        body: fd,
      },
      180_000,
    );
  },
  downloadDocumentBlob: async (docId: string): Promise<Blob> => {
    const res = await rawFetch(`/documents/${docId}/download`);
    if (!res.ok) throw new ApiError(await parseError(res), res.status);
    return res.blob();
  },

  // Hybrid CAG + RAG Q&A
  queryRag: (payload: {
    tender_id?: string | null;
    category?: string | null;
    issuing_authority?: string | null;
    portal_slug?: string | null;
    include_org_profile?: boolean;
    question: string;
    document_version_ids?: string[];
    max_citations?: number;
  }) =>
    request<RagQueryResponse>(
      "/rag/query",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      90_000,
    ),

  // Resume-Maker Bid Packet Builder
  generateBid: (
    tenderId: string,
    payload: { organization_tier?: OrganizationTier; custom_notes?: string } = {},
  ) =>
    request<BidPacket>(`/bids/${tenderId}/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBid: (tenderId: string) => request<BidPacket>(`/bids/${tenderId}`),
  exportBidBlob: async (tenderId: string, format: "pdf" | "docx"): Promise<Blob> => {
    const res = await rawFetch(`/bids/${tenderId}/export?format=${format}`);
    if (!res.ok) throw new ApiError(await parseError(res), res.status);
    return res.blob();
  },

  // 4-Hr Websites Sync & Alerts
  listWebsites: () => request<WebsiteLink[]>("/websites"),
  storeWebsite: (body: {
    name: string;
    website_url: string;
    tender_id?: string;
    sync_interval_hours?: number;
  }) => request<WebsiteLink>("/websites", { method: "POST", body: JSON.stringify(body) }),
  syncWebsiteNow: (websiteId: string) =>
    request<WebsiteSyncResult>(`/websites/${websiteId}/sync`, { method: "POST" }),
  listAlerts: () => request<{ items: AlertItem[]; total: number }>("/alerts"),
  logout: async (): Promise<void> => {
    try {
      await rawFetch("/auth/logout", { method: "POST" }, false);
    } finally {
      sessionStore.clear();
    }
  },
};
