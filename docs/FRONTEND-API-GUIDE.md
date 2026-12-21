# Tender Intelligence Platform — Frontend API Integration Guide

> **Live Production API Base URL:** `https://tender-intelligence-api-79n3.onrender.com/api/v1`  
> **Live Interactive Swagger UI:** `https://tender-intelligence-api-79n3.onrender.com/docs`  
> **Live OpenAPI JSON Spec:** `https://tender-intelligence-api-79n3.onrender.com/openapi.json`  
> **Source Implementation:** [`backend/app/api/v1/router.py`](../backend/app/api/v1/router.py) · [`frontend/src/lib/api-client.ts`](../frontend/src/lib/api-client.ts)

---

## 1. Executive Summary & Frontend Connectivity Check

**Can `https://tender-intelligence-api-79n3.onrender.com/api/v1/auth/register` (and all `/api/v1/*` routes) connect to the frontend?**  
**Yes.** Verified directly against the live Render deployment:

- `GET /api/v1/health` returns `200 OK` with `{"status":"ok","database":"connected"}`.
- `OPTIONS /api/v1/auth/register` with `Origin: http://localhost:5173` returns `200 OK` with:
  - `access-control-allow-origin: http://localhost:5173`
  - `access-control-allow-credentials: true`
  - `access-control-allow-methods: DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT, QUERY`
  - `access-control-allow-headers: content-type,authorization`

### Required Frontend & Render Environment Setup

| Scenario | Frontend Setting | Render Setting (`ALLOWED_ORIGINS`) |
| --- | --- | --- |
| **Local Vite (`http://localhost:5173`)** | Point requests to `https://tender-intelligence-api-79n3.onrender.com/api/v1` (or keep Vite proxy for local backend `http://127.0.0.1:8000`) | Already allows `http://localhost:5173,http://localhost:3000` |
| **Deployed Frontend (Vercel / Netlify / Render)** | Set `VITE_API_BASE_URL=https://tender-intelligence-api-79n3.onrender.com/api/v1` and prefix `fetch` calls with it in [`frontend/src/lib/api-client.ts`](../frontend/src/lib/api-client.ts) | Add your production frontend origin (e.g. `https://your-app.vercel.app`) to `ALLOWED_ORIGINS` in Render Dashboard -> `tender-intelligence-api` -> **Environment** |

> **Current Frontend Note:** [`frontend/src/lib/api-client.ts`](../frontend/src/lib/api-client.ts#L71-L73) currently calls relative paths (`/api/v1${path}`). That relies on Vite's dev proxy ([`frontend/vite.config.ts`](../frontend/vite.config.ts#L7)) to reach `http://127.0.0.1:8000`. To connect a deployed frontend (or hit Render directly from local React), prepend `import.meta.env.VITE_API_BASE_URL ?? "/api/v1"`.

---

## 2. Authentication Architecture & Token Flow

In production (`APP_ENV=production`, `ALLOW_DEV_AUTH_BYPASS=false`), every protected endpoint requires:

```http
Authorization: Bearer <access_token>
```

```mermaid
sequenceDiagram
    participant UI as Frontend App
    participant API as Render FastAPI (/api/v1)
    UI->>API: POST /auth/register or /auth/login
    API-->>UI: 201/200 { access_token, refresh_token, expires_in, user }
    UI->>API: GET /tenders (Authorization: Bearer access_token)
    alt Access token valid
        API-->>UI: 200 JSON payload
    else Access token expired (401)
        UI->>API: POST /auth/refresh { refresh_token }
        API-->>UI: 200 New { access_token, refresh_token, expires_in, user }
        UI->>API: Retry original request with new access_token
    end
```

### Standard Error & Trace Format

- Validation failures return HTTP `422 Unprocessable Entity` with `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`.
- Business/Auth errors return HTTP `400`, `401`, `403`, `404`, `409`, or `503` with `{"detail": "<human-readable message>"}`.
- Every HTTP response includes an `X-Trace-Id` header for debugging server logs.

---

## 3. Complete Endpoint Reference (All 44 Endpoints)

Every path below is appended to:
`https://tender-intelligence-api-79n3.onrender.com/api/v1`

---

### 3.1 Health

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Verifies API and PostgreSQL connectivity. Returns `{"status": "ok", "database": "connected"}` (`503` if DB unreachable). |

---

### 3.2 Authentication & User Profile (`/auth`)

| Method | Path | Auth | Status | Description |
| --- | --- | --- | --- | --- |
| `POST` | `/auth/register` | Public | `201` / `409` | Create user + isolated organization, issue JWT + refresh token. |
| `POST` | `/auth/login` | Public | `200` / `401` | Authenticate existing user and issue JWT + refresh token. |
| `POST` | `/auth/demo` | Public | `201` | Provision a demo organization/user seeded with sample tenders for instant login. |
| `POST` | `/auth/refresh` | Public | `200` / `401` | Rotate refresh token and issue a fresh JWT pair. |
| `GET` | `/auth/me` | Bearer | `200` | Fetch current authenticated user profile. |
| `PATCH` | `/auth/me` | Bearer | `200` | Update `full_name`, `phone_number`, `job_title`, `preferred_language`, or `notification_preferences`. |
| `POST` | `/auth/forgot-password` | Public | `200` | Issue a 30-min single-use reset token (`reset_token` is `null` in production; returned only in non-production). |
| `POST` | `/auth/reset-password` | Public | `200` / `400` | Consume single-use reset token, set `new_password`, and revoke active refresh tokens. |

#### `POST /auth/register`
Request JSON:
```json
{
  "email": "founder@acmeinfra.in",
  "password": "StrongPassword123",
  "full_name": "Anurag Rokade",
  "organization_name": "Acme Infra Pvt Ltd"
}
```
- Constraints: `email` (5–254 chars), `password` (8–128 chars), `full_name` (1–160 chars), `organization_name` (optional).
- Response (`201 Created`):
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 900,
  "refresh_token": "<opaque_token>",
  "user": {
    "id": "uuid",
    "organization_id": "uuid",
    "email": "founder@acmeinfra.in",
    "full_name": "Anurag Rokade",
    "phone_number": null,
    "job_title": null,
    "preferred_language": "en",
    "notification_preferences": {},
    "avatar_storage_path": null,
    "email_verified_at": null,
    "mfa_enabled": false,
    "role": "owner",
    "is_active": true,
    "last_login_at": "2026-12-18T18:30:00Z",
    "created_at": "2026-12-18T18:30:00Z"
  }
}
```

#### `POST /auth/login`
```json
{
  "email": "founder@acmeinfra.in",
  "password": "StrongPassword123"
}
```
Returns `200 OK` with the same `AuthTokenResponse` shape as `/auth/register`.

#### `POST /auth/refresh`
```json
{
  "refresh_token": "<opaque_refresh_token_min_32_chars>"
}
```
Returns `200 OK` with a rotated `AuthTokenResponse`.

#### `PATCH /auth/me` (Bearer)
All fields optional:
```json
{
  "full_name": "Anurag Rokade",
  "phone_number": "+91-9876543210",
  "job_title": "Managing Director",
  "preferred_language": "en",
  "notification_preferences": { "email_alerts": true }
}
```

#### `POST /auth/forgot-password` & `POST /auth/reset-password`
```json
// 1) POST /auth/forgot-password
{ "email": "founder@acmeinfra.in" }
// Response: { "status": "ok", "message": "If an account matches...", "reset_token": null, "expires_in_minutes": 30 }

// 2) POST /auth/reset-password
{ "token": "<reset_token_min_16_chars>", "new_password": "NewStrongPassword123" }
// Response: { "status": "ok", "message": "Password has been reset successfully. You can now log in with your new password." }
```

---

### 3.3 Categories, Company Profile & Certificates (`/categories`, `/organizations`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/categories` | Public | List seeded categories (`?active_only=true\|false`). |
| `POST` | `/categories` | Bearer | Create or update a category (`slug`, `display_name`, `description`, `keywords[]`, `is_active`, `sort_order`). |
| `GET` | `/organizations/categories` | Public | Convenience list of tender categories for onboarding/filters. |
| `GET` | `/organizations/me` | Bearer | Get current organization's full bidder profile (turnover, MSME status, GST/PAN/Udyam, signatory, past projects). |
| `PATCH` | `/organizations/me` | Bearer | Update organization profile fields (used for Eligibility Check & Bid Packet generation). |
| `GET` | `/organizations/me/certificates` | Bearer | List uploaded compliance certificates in the company vault. |
| `POST` | `/organizations/me/certificates` | Bearer | Upload a certificate file (`multipart/form-data`). |
| `PATCH` | `/organizations/me/certificates/{certificate_id}` | Bearer | Update certificate `verification_status` (`verified`, `pending_review`, `rejected`) & `review_notes`. |
| `DELETE` | `/organizations/me/certificates/{certificate_id}` | Bearer | Remove a certificate from the vault. |
| `GET` | `/organizations/me/certificates/{certificate_id}/download` | Bearer | Download certificate binary file (use `fetch` with `Authorization` header -> `Blob`). |

#### `PATCH /organizations/me` (Bearer)
All fields optional:
```json
{
  "name": "Acme Infra Pvt Ltd",
  "business_categories": ["roads-highways", "smart-city"],
  "preferred_states": ["Maharashtra", "Gujarat"],
  "annual_turnover_inr": 250000000,
  "is_msme_registered": true,
  "max_emd_inr": 5000000,
  "organization_tier": "msme",
  "gst_number": "27ABCDE1234F1Z5",
  "pan_number": "ABCDE1234F",
  "udyam_number": "UDYAM-MH-01-0001234",
  "registered_address": "101 MG Road",
  "registered_city": "Pune",
  "registered_state": "Maharashtra",
  "registered_postal_code": "411001",
  "registered_country": "IN",
  "signatory_name": "Anurag Rokade",
  "signatory_designation": "Director",
  "contact_email": "bids@acmeinfra.in",
  "contact_phone": "+91-9876543210",
  "website_url": "https://acmeinfra.in",
  "organization_size": "11-50",
  "business_description": "Civil roads and municipal drainage contractor.",
  "certifications": ["ISO 9001:2015", "PWD Class A"],
  "past_projects": [
    { "title": "NH-48 Widening", "client": "NHAI", "value_inr": 120000000, "year": 2024 }
  ]
}
```

#### `POST /organizations/me/certificates` (`multipart/form-data`, Bearer)
Form fields:
- `file` *(binary file, required)*
- `certificate_type` *(required)*: `turnover_cert` | `work_order` | `contractor_registration` | `gst_cert` | `pan_card` | `udyam_cert` | `iso_cert` | `other`
- `certificate_title` *(string, required)*
- `verification_status` *(optional, default `"verified"`)*: `verified` | `pending_review` | `rejected`
- `review_notes` *(optional string)*

---

### 3.4 Tenders Discovery, Analytics, Saved Searches, Eligibility & Decisions (`/tenders`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/tenders` | Bearer | Cursor-paginated tender search with filters & sorting. |
| `POST` | `/tenders` | Bearer | Manually register a tender record (`portal_slug`, `title`, `tender_url`, etc.). |
| `GET` | `/tenders/summary` | Bearer | Dashboard KPI counts + breakdowns `by_portal`, `by_category`, `by_budget_bracket`. |
| `GET` | `/tenders/suggestions` | Bearer | Personalized tender recommendations (`?limit=...`) with match `score` & `reason`. |
| `POST` | `/tenders/sync-live-portals` | Bearer | Fetch latest public procurement opportunities from live configured portals. |
| `GET` | `/tenders/action-queue` | Bearer | High-priority alerts/rechecks/deadlines for the dashboard action queue. |
| `GET` | `/tenders/saved-searches` | Bearer | List user's saved tender filter presets. |
| `POST` | `/tenders/saved-searches` | Bearer | Save a filter preset (`search_name`, `search_filters`, `alerts_enabled`). |
| `DELETE` | `/tenders/saved-searches/{search_id}` | Bearer | Delete a saved search preset. |
| `GET` | `/tenders/{tender_id}` | Bearer | Full tender detail + portal info (`portal_name`, `portal_listing_url`). |
| `POST` | `/tenders/{tender_id}/activity` | Bearer | Record user action (`action`: `"viewed"` \| `"saved"` \| `"dismissed"`, optional `details` object). |
| `GET` | `/tenders/{tender_id}/eligibility` | Bearer | Evaluate company profile & certificates against tender criteria (`overall_score`, `eligible`, `checks[]`). |
| `POST` | `/tenders/{tender_id}/eligibility/recheck` | Bearer | Force re-evaluation after profile/certificate or corrigendum update. |
| `GET` | `/tenders/{tender_id}/decision` | Bearer | Get saved bid decision (`bid` / `hold` / `no_bid`) if any. |
| `POST` | `/tenders/{tender_id}/decision` | Bearer | Save bid decision (`bid_decision`, `decision_reason`, `portal_deadline_verified`). |
| `GET` | `/tenders/{tender_id}/updates` | Bearer | Corrigendum/amendment diff rows (`diffs[]`), version timeline (`versions[]`), and `out_of_date_banner`. |
| `GET` | `/tenders/{tender_id}/requirements` | Bearer | Extracted clause/requirement items (`category`, `title`, `detail`, `page_number`, `severity`). |

#### `GET /tenders` Query Parameters (Bearer)
- `q` (search text), `status`, `portal_slug`, `category`, `location_state`, `location_city`
- `saved_only` (boolean), `msme_exempt` (boolean), `max_emd` (int), `max_value` (int)
- `sort` (string), `cursor` (string), `limit` (int)
- Response (`TenderListOut`): `{ "items": [TenderOut...], "next_cursor": "...", "has_more": false, "limit": 20 }`

#### `POST /tenders/{tender_id}/decision` (Bearer)
```json
{
  "bid_decision": "bid",
  "decision_reason": "Turnover and PWD Class A registration meet all clauses.",
  "portal_deadline_verified": true
}
```
(`bid_decision` enum: `"bid"` | `"hold"` | `"no_bid"`).

---

### 3.5 Documents Upload, One-Click Analyze, Excerpt & Download (`/documents`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/documents` | Bearer | List indexed documents (optional `?tender_id=<uuid>`). |
| `POST` | `/documents/upload-url` | Bearer | Request a Supabase signed upload URL (`{ tender_id, filename, sha256 }`). |
| `POST` | `/documents/upload` | Bearer | Upload & index a PDF/DOCX attached to an existing `tender_id` (`multipart/form-data`). |
| `POST` | `/documents/analyze-upload` | Bearer | **One-click upload & full pipeline**: creates tender + indexes PDF + runs eligibility, extracted requirements, compliance rules, bid packet, and AI brief (`multipart/form-data`). |
| `GET` | `/documents/{document_id}/excerpt` | Bearer | Fast in-app source viewer text for a specific page (`?page=1`). |
| `GET` | `/documents/{document_id}/download` | Bearer | Download original PDF/DOCX binary (`fetch` with `Authorization` header -> `Blob`). |

#### `POST /documents/upload` (`multipart/form-data`, Bearer)
- `tender_id` *(UUID string, required)*
- `file` *(binary PDF/DOCX, required)*
- `replaces_document_id` *(UUID string, optional)*
- `document_category` *(optional, default `"notice"`)*: `"notice"` | `"corrigendum"` | `"annexure"` | `"boq"`

#### `POST /documents/analyze-upload` (`multipart/form-data`, Bearer)
- `file` *(binary PDF, required)*
- `custom_title` *(optional string)*
- `organization_tier` *(optional string)*
- Returns `201 Created`: `{ tender, document, eligibility, bid_packet, extracted_requirements, compliance_rules, ai_brief, pages_parsed, chunks_indexed, deduplicated }`.

---

### 3.6 Hybrid RAG AI Document Q&A (`/rag`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/rag/query` | Bearer | Ask natural-language questions over indexed tender chunks with grounded page citations and procurement guardrail checks. |

Request JSON:
```json
{
  "tender_id": "uuid-or-null",
  "question": "What is the minimum average annual turnover and EMD requirement?",
  "document_version_ids": [],
  "max_citations": 5
}
```
- `question` length: `3–2000`; `max_citations`: `1–10` (default `5`).
- Response (`200 OK`):
```json
{
  "status": "answered",
  "answer": "...",
  "citations": [
    {
      "tender_id": "uuid",
      "document_version_id": "uuid",
      "page_number": 4,
      "section_path": "Clause 3.1",
      "quote": "...",
      "score": 0.89
    }
  ],
  "summary_points": ["..."],
  "compliance_rules": [
    { "rule_code": "...", "title": "...", "applies": true, "explanation": "..." }
  ],
  "warnings": [],
  "provider_used": "extractive",
  "guardrail_flags": []
}
```
(`status` enum: `"answered"` | `"insufficient_evidence"`).

---

### 3.7 Bid Packet Builder & Export (`/bids`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/bids/{tender_id}/generate` | Bearer | Generate checklist (`required_documents[]`), draft sections, and `completeness_score`. |
| `GET` | `/bids/{tender_id}` | Bearer | Retrieve previously generated bid packet for a tender. |
| `GET` | `/bids/{tender_id}/export` | Bearer | Export bid packet as downloadable PDF or DOCX (`?format=pdf` or `?format=docx`). |

`POST /bids/{tender_id}/generate` Request JSON (both optional):
```json
{
  "organization_tier": "msme",
  "custom_notes": "Highlight NH-48 completion certificate."
}
```

---

### 3.8 Portals, Ingestion Runs, Monitored Websites & Alerts (`/ingestion`, `/websites`, `/alerts`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/ingestion/portals` | Bearer | Register a procurement portal (`name`, `slug`, `listing_url`, `allowed_domains[]`, `scraper_config`, `crawl_limits`). |
| `GET` | `/ingestion/portals` | Bearer | List configured procurement portals. |
| `POST` | `/ingestion/runs` | Bearer | Trigger a portal crawl run (`{ portal_id, idempotency_key? }`). |
| `GET` | `/ingestion/runs/{run_id}` | Bearer | Poll crawl run status (`queued`, `running`, `succeeded`, `failed`, `permanently_failed`) & `stats`. |
| `POST` | `/websites` | Bearer | Add a tender webpage to auto-sync (`name`, `website_url`, `sync_interval_hours` 1–168, default `4`). |
| `GET` | `/websites` | Bearer | List monitored websites with `last_fetched_at`, `next_fetch_at`, `last_status`. |
| `POST` | `/websites/sync-due` | Bearer | Sync all websites whose `next_fetch_at` is due. |
| `POST` | `/websites/{website_id}/sync` | Bearer | Immediately fetch, diff (`content_changed`), and re-index one website (`website_id`). |
| `GET` | `/alerts` | Bearer | List deadline, corrigendum, and sync alerts (`?limit=...`). |

---

## 4. Frontend Integration Tips & Gotchas

1. **Multipart Uploads (`FormData`):** Never set `Content-Type: application/json` when calling `/documents/upload`, `/documents/analyze-upload`, or `/organizations/me/certificates`; let the browser set `multipart/form-data; boundary=...`.
2. **Authenticated File Downloads:** Endpoints `/documents/{document_id}/download`, `/organizations/me/certificates/{certificate_id}/download`, and `/bids/{tender_id}/export` require the `Authorization: Bearer` header. Fetch them as `Blob` (`res.blob()`) and open via `URL.createObjectURL(blob)` rather than a plain `<a href="...">`.
3. **Render Free Tier Behavior:**
   - **Cold Starts:** After ~15 minutes of inactivity on Render Free, the first request may take 30–60 seconds while the container wakes up. Show a friendly loading state on initial login/health check.
   - **Memory Limits (512 MB RAM):** Lightweight endpoints (Auth, Tenders, Categories, Organizations, Alerts, Bid Decisions) run easily inside 512 MB. Heavy PDF embedding/semantic search (`POST /documents/upload`, `/documents/analyze-upload`, `/rag/query`) lazy-loads `intfloat/multilingual-e5-base`, which can exceed 512 MB on Render Free unless upgraded to a `>= 2 GB` instance.
