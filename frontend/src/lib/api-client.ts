import type {
  AlertItem,
  AuthTokenResponse,
  BidPacket,
  CategoryMaster,
  DocumentRecord,
  DocumentUploadResult,
  LoginOtpChallengeResponse,
  LoginResponse,
  Organization,
  OrganizationTier,
  RagQueryResponse,
  Tender,
  TenderEligibility,
  TenderListOut,
  TenderSuggestion,
  TenderSummary,
  User,
  WebsiteLink,
  WebsiteSyncResult,
} from "../types/api";

const STORAGE_KEY = "tender_intel.session";
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(
  /\/+$/,
  "",
);

export interface StoredSession {
  access_token: string;
  refresh_token: string;
  user: User;
}

export const sessionStore = {
  get(): StoredSession | null {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? (JSON.parse(raw) as StoredSession) : null;
    } catch {
      return null;
    }
  },
  set(data: StoredSession): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  },
  clear(): void {
    localStorage.removeItem(STORAGE_KEY);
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
]);

function notifySessionExpired(): void {
  sessionStore.clear();
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("tender-intel:session-expired"));
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (body.detail) return JSON.stringify(body.detail);
  } catch {
    // Fallback to HTTP status text
  }
  return `Request failed (${res.status})`;
}

async function rawFetch(
  path: string,
  init: RequestInit = {},
  allowRefresh = true,
): Promise<Response> {
  const current = sessionStore.get();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const skipAuth = AUTH_NO_REFRESH_PATHS.has(path);
  if (current?.access_token && !skipAuth) {
    headers.set("Authorization", `Bearer ${current.access_token}`);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  if (res.status === 401 && allowRefresh && !skipAuth && current?.refresh_token) {
    const refreshRes = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: current.refresh_token }),
    });
    if (refreshRes.ok) {
      const next = (await refreshRes.json()) as AuthTokenResponse;
      sessionStore.set({
        access_token: next.access_token,
        refresh_token: next.refresh_token,
        user: next.user,
      });
      return rawFetch(path, init, false);
    }
    notifySessionExpired();
  } else if (res.status === 401 && !skipAuth && current?.access_token) {
    notifySessionExpired();
  }
  return res;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await rawFetch(path, init);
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
  msme_exempt?: boolean;
  max_emd?: number;
  status?: string;
  cursor?: string;
  limit?: number;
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
    organization_name: string;
  }) =>
    request<AuthTokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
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
    estimated_value_inr?: number;
    emd_amount_inr?: number;
    is_msme_exempt?: boolean;
    title: string;
    issuing_authority?: string;
    reference_number?: string;
    tender_url: string;
    deadline_at?: string;
  }) => request<Tender>("/tenders", { method: "POST", body: JSON.stringify(body) }),
  getSummary: () => request<TenderSummary>("/tenders/summary"),
  getSuggestions: () => request<{ items: TenderSuggestion[] }>("/tenders/suggestions"),
  getEligibility: (tenderId: string) =>
    request<TenderEligibility>(`/tenders/${tenderId}/eligibility`),
  getTenderRequirements: (tenderId: string) =>
    request<{ tender_id: string; items: import("../types/api").ExtractedRequirement[] }>(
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
    return request<DocumentUploadResult>("/documents/upload", { method: "POST", body: fd });
  },
  analyzeUploadPdf: (
    file: File,
    opts?: { customTitle?: string; organizationTier?: OrganizationTier },
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts?.customTitle?.trim()) fd.append("custom_title", opts.customTitle.trim());
    if (opts?.organizationTier) fd.append("organization_tier", opts.organizationTier);
    return request<import("../types/api").AnalyzeUploadResult>("/documents/analyze-upload", {
      method: "POST",
      body: fd,
    });
  },
  downloadDocumentBlob: async (docId: string): Promise<Blob> => {
    const res = await rawFetch(`/documents/${docId}/download`);
    if (!res.ok) throw new Error(await parseError(res));
    return res.blob();
  },

  // Hybrid RAG Q&A
  queryRag: (payload: { tender_id?: string | null; question: string; max_citations?: number }) =>
    request<RagQueryResponse>("/rag/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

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
    if (!res.ok) throw new Error(await parseError(res));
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
};
