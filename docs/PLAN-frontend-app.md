# Plan: Tender Intelligence Web Frontend & Backend Parity (`PLAN-frontend-app.md`)

**Goal:** Build a complete, production-ready web frontend inside `tender-intelligence/frontend/` matching the uploaded Tender Intelligence / Tender247 UI mockups and connect every workflow end-to-end to the FastAPI + Supabase backend (`auth`, multi-category discovery, MSME/Enterprise Vault, 10k-page PDF storage upload, Hybrid RAG Q&A with page citations, Eligibility Scoring, and Resume-Maker PDF/DOCX Bid Builder).

> **Mode:** Planning only (`docs/PLAN-frontend-app.md`). No application code written yet.

---

## 1. Recommended Tech Stack & `ui-ux-pro-max` Design System

- **Framework:** **Next.js 15 (App Router, TypeScript)** — gives SEO-ready public marketing landing page (`/`), clean route groups for `(auth)` vs `(workspace)`, loading/Suspense streaming boundaries, and built-in `/api/backend/[...path]` rewrite proxy (eliminating browser CORS issues and keeping tokens clean).
- **Styling & UI Kit:** **Tailwind CSS v4** + **shadcn/ui** (Radix accessible primitives) + **Lucide React** icons (zero emoji icons).
- **Data Fetching & State:** **TanStack Query v5** (caching, cursor pagination, optimistic activity logs) + **React Hook Form + Zod** (Company Vault & Bid Builder forms) + **Recharts** (category & deadline analytics).
- **Design System Tokens (`ui-ux-pro-max`: Data-Dense Dashboard + Procurement Trust):**
  - **Sidebar Surface:** Deep Navy `#0F1E3E` (`#1E293B` hover, `#2563EB` / `#4F46E5` active pill)
  - **App Canvas & Cards:** Slate Light `#F8FAFC` background, `#FFFFFF` cards with crisp `1px solid #E2E8F0` borders
  - **Primary Accent & CTA:** Cobalt / Indigo `#1E40AF` / `#4F46E5` (`#3B82F6` secondary)
  - **Semantic Status Colors:** Eligible `#16A34A` / `#DCFCE7`, Attention / Missing `#D97706` / `#FEF3C7`, Critical `#DC2626` / `#FEE2E2`
  - **Typography:** `Fira Sans` / `Plus Jakarta Sans` (UI headings & body) + `Fira Code` (`tabular-nums` for INR Cr/Lakh amounts, percentages, Tender Reference IDs, GST/Udyam numbers, and Page/Clause citations)

---

## 2. Screen-to-Backend Pipeline Mapping (Audit of Uploaded Mockups)

### What Already Exists on `feat/phase1-foundation`
| UI Screen / Mockup Panel | Existing Backend Endpoint(s) |
|---|---|
| **Login / Register / User Menu** (`ABC Constructions · Enterprise Member`) | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me` |
| **Dashboard KPI Cards & Analytics** (`Total Tenders Tracked`, `Upcoming Deadlines`, Sector charts) | `GET /api/v1/tenders/summary` (`total_open_tenders`, `closing_next_7_days`, `msme_exempt_count`, `by_category`, `by_portal`) |
| **Search & Multi-Category Tender Feed** (`Department`, `Category`, `State`, `MSME Exempt`, `Max EMD`, `Due Date`, Cursor Pagination) | `GET /api/v1/tenders`, `GET /api/v1/categories`, `GET /api/v1/tenders/suggestions` |
| **Tender Detail Overview & Timeline** (`Estimated Cost`, `EMD`, `MSME Preference`, `Track Activity`) | `GET /api/v1/tenders/{id}`, `POST /api/v1/tenders/{id}/activity` |
| **4-Hr Website URL Auto-Sync Manager** (Add portal/RFP URL, trigger sync, inspect hash/next fetch) | `POST /api/v1/websites`, `GET /api/v1/websites`, `POST /api/v1/websites/{id}/sync`, `POST /api/v1/websites/sync-due` |
| **10k-Page PDF Upload & Indexer** (Direct signed upload URL + streaming chunked upload + dedup) | `POST /api/v1/documents/upload-url`, `POST /api/v1/documents/upload`, `GET /api/v1/documents` |
| **Missing Documents Checklist & Resume-Maker Bid Export** (MSME / Partnership / Enterprise tracks, PDF + DOCX download) | `POST /api/v1/bids/{id}/generate`, `GET /api/v1/bids/{id}`, `GET /api/v1/bids/{id}/export?format=pdf\|docx` |
| **Company Profile / Compliance Vault** (`organization_tier`, `gst_number`, `pan_number`, `udyam_number`, `annual_turnover_inr`, `certifications`, `past_projects`) | `GET /api/v1/organizations/me`, `PATCH /api/v1/organizations/me` |

### Backend Gaps Identified for 100% Mockup Parity (Phase 1 Scope)
1. **Grounded Answer Synthesis in `POST /api/v1/rag/query` (`app/api/v1/rag.py`):**
   - *Current state:* Returns retrieved `citations` plus a fixed placeholder `answer` string.
   - *Required fix:* Add optional Gemini synthesis (using `GEMINI_API_KEY` when configured) or clean extractive clause-answer assembly with prompt-injection isolation and fail-closed citation validation (mirroring Notebook 02) so the **Ask AI** widget renders real answers like *"The minimum average annual turnover required is INR 50 Lakh (Page 2, Section 2.1)"*.
2. **Tender Eligibility Check Endpoint (`GET /api/v1/tenders/{tender_id}/eligibility`):**
   - *Current state:* Missing dedicated scoring endpoint for the `85% Overall Match` ring + rule-by-rule checkmarks (`Turnover`, `EMD / MSME Waiver`, `Category Match`, `State Preference`, `Certifications & Vault Docs`).
   - *Required fix:* Add deterministic comparator between `TenderRecord` and `OrganizationRecord` returning `{ overall_score, eligible, checks: [{ label, status: "matched"|"warning"|"missing", detail }] }`.
3. **Alerts Feed Endpoint (`GET /api/v1/alerts`):**
   - *Current state:* `activity_logs` captures `website.updated`, `document.uploaded`, `bid.generated`, and tenders store `deadline_at`, but no combined notification feed exists for the top bell (`Alerts (3)`).
   - *Required fix:* Add lightweight SQL query returning upcoming deadline alerts (<= 7 days) + recent `website.updated` / corrigendum events.
4. **Document Preview / Signed Download URL (`GET /api/v1/documents/{document_id}/download-url`) + CORS:**
   - *Required fix:* Return Supabase Storage signed download URL (or dev local file stream) for the `"View Document ->"` / PDF thumbnail preview card, and add `http://localhost:3000,http://127.0.0.1:3000` to `ALLOWED_ORIGINS` in `backend/app/core/config.py`.

---

## 3. Proposed Repository & Frontend Folder Structure

```text
tender-intelligence/
├── backend/                          # Existing FastAPI + Supabase Modular Monolith
├── notebooks/                        # Existing Jupyter Ingestion & RAG Evaluation Notebooks
├── docs/
│   ├── RUNBOOK.md
│   └── PLAN-frontend-app.md          # This execution plan
└── frontend/                         # NEW: Next.js 15 App Router (TypeScript + Tailwind v4)
    ├── package.json
    ├── next.config.ts                # Proxies /api/v1/* -> NEXT_PUBLIC_API_BASE_URL (FastAPI)
    ├── tsconfig.json
    ├── .env.local.example            # NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
    ├── components.json               # shadcn/ui configuration
    └── src/
        ├── app/
        │   ├── layout.tsx            # Root fonts (Fira Sans + Fira Code), QueryProvider, Toaster
        │   ├── globals.css           # Tailwind v4 tokens & design system palette
        │   ├── (marketing)/
        │   │   └── page.tsx          # Public Landing Page (Hero, 5 Feature Pillars, Login/Get Started)
        │   ├── (auth)/
        │   │   ├── login/page.tsx
        │   │   └── register/page.tsx
        │   └── (workspace)/
        │       ├── layout.tsx        # Authenticated Deep-Navy Sidebar + Top Ctrl+K Search + Alerts Bell
        │       ├── dashboard/page.tsx        # KPIs, Hero AI bar, Active Tender Quick View, Checklist Alert
        │       ├── tenders/
        │       │   ├── page.tsx              # Multi-category Search, MSME/EMD Filters, Saved/Suggestions
        │       │   └── [id]/page.tsx         # Detail Tabs (Overview, Requirements, Eligibility, Docs, Q&A)
        │       ├── ask-ai/page.tsx           # Fullscreen Hybrid RAG Q&A + Page/Clause Evidence Drawer
        │       ├── eligibility/page.tsx      # 85% Match Donut Chart + Vault Rule Matrix + Quick Fix
        │       ├── bid-builder/
        │       │   └── [tenderId]/page.tsx   # Resume-Maker Checklist, Live Preview, PDF/DOCX Download
        │       ├── websites/page.tsx         # Store Portal/RFP URLs for 4-hr Sync + Manual Sync Now
        │       ├── alerts/page.tsx           # Corrigendum & Approaching Deadline Feed
        │       ├── analytics/page.tsx        # Category Distribution, Portal Breakdown, MSME Metrics
        │       └── settings/page.tsx         # Company Vault (MSME / Partnership / Enterprise + Past Projects)
        ├── components/
        │   ├── ui/                   # Reusable shadcn/ui primitives (Button, Card, Badge, Dialog, Tabs, Table)
        │   ├── layout/
        │   │   ├── Sidebar.tsx       # Deep-Navy nav rail + Org Tier badge ("Enterprise" / "MSME")
        │   │   ├── Topbar.tsx        # Global Ctrl+K Command Palette search, Alerts Bell, Profile menu
        │   │   └── CommandSearch.tsx # Keyboard shortcut tender/question jump palette
        │   └── feedback/             # EmptyState, LoadingSkeleton, ErrorBanner, CitationBadge
        ├── features/                 # Domain-grouped components & React Query hooks (SRP, zero bloat)
        │   ├── auth/                 # useAuth(), token refresh interceptor, ProtectedGuard
        │   ├── tenders/              # FilterSidebar, TenderCard, TenderKeyInfoGrid, AddTenderModal
        │   ├── documents/            # LargePdfUploader (multipart + signed URL), DocumentTable
        │   ├── rag-qa/               # AskAiPanel, CitationSourceCard, PageEvidenceSnippet
        │   ├── eligibility/          # MatchScoreDonut, RuleComparisonList, CompanyProfileSummaryCard
        │   ├── bid-builder/          # ChecklistStatusTable, ResumeSectionEditor, ExportPdfDocxButtons
        │   ├── websites/             # WebsiteUrlForm, SyncStatusBadge, RunSyncButton
        │   └── vault/                # TierSelector (MSME/Partnership/Enterprise), PastProjectsRepeater
        ├── lib/
        │   ├── api-client.ts         # Typed fetch client + Bearer injection + auto-401 refresh retry
        │   ├── formatters.ts         # formatInrLakhsCrores(), formatDeadlineCountdown(), slug labels
        │   └── query-client.ts       # TanStack Query defaults & shared query keys
        └── types/
            └── api.ts                # TypeScript interfaces matching backend Pydantic schemas 1:1
```

---

## 4. Phased Implementation Plan & Verification Gate

### Phase 1: Backend Parity Extensions (`backend/`) — *Agent: `backend-specialist`*
1. Add grounded synthesis (Gemini / extractive fallback) + fail-closed citation check inside `app/api/v1/rag.py`.
2. Add `GET /api/v1/tenders/{tender_id}/eligibility` evaluator comparing tender limits against Organization Vault.
3. Add `GET /api/v1/alerts` combining deadline reminders and `activity_logs` update events.
4. Add `GET /api/v1/documents/{document_id}/download-url` and extend `ALLOWED_ORIGINS` with `http://localhost:3000,http://127.0.0.1:3000`.
5. Add pytest unit & integration tests covering eligibility, RAG synthesis, alerts, and download-url endpoints.

### Phase 2: Frontend Foundation & Auth Shell (`frontend/`) — *Agent: `frontend-specialist`*
1. Scaffold Next.js 15 TypeScript app with Tailwind CSS v4, shadcn/ui, `Fira Sans` / `Fira Code`, and `/api/v1/*` proxy rewrite in `next.config.ts`.
2. Implement `src/lib/api-client.ts` (JWT access + automatic `/auth/refresh` on 401), `src/types/api.ts`, and `(marketing)/page.tsx` landing page + `(auth)/login` & `(auth)/register` screens matching Screenshot 2's hero.
3. Implement `(workspace)/layout.tsx` (Deep-Navy Sidebar, `Ctrl+K` Command Palette search, Alerts Bell badge, Company Tier footer badge).

### Phase 3: Core Discovery, Detail Workspace & 4-Hr Websites Sync — *Agent: `frontend-specialist`*
1. Build `/dashboard` matching Screenshot 1 (4 KPI cards from `/tenders/summary`, AI Quick Hero banner, Suggested/Selected tender inspector, Missing Docs & AI Answer side widgets).
2. Build `/tenders` (multi-category sidebar backed by `/categories`, MSME EMD exempt toggle, Max EMD slider, State filter, cursor `"Load More"` pagination) and `/websites` (4-hour URL queue manager).
3. Build `/tenders/[id]` tabbed workspace (`Overview`, `Requirements Checklist`, `Eligibility`, `Documents + Large PDF Upload`, `Q&A`, `Timeline/Sync`).

### Phase 4: Ask AI, Eligibility Matrix, Company Vault & Resume-Maker Bid Builder — *Agent: `frontend-specialist`*
1. Build `/ask-ai` split view with question thread, grounded answer card, `Page X · Clause` citation pills, and raw evidence snippet highlight.
2. Build `/eligibility` & `/settings` (Company Vault form supporting **MSME/Udyam**, **Partnership/LLP**, and **Large Enterprise** tracks + `PastProjectsRepeater` + `85% Match` donut chart).
3. Build `/bid-builder/[tenderId]` interactive Resume-Maker previewer (editable custom notes, readiness score bar, checklist status badges, one-click `.pdf` and `.docx` downloads from `/api/v1/bids/{tender_id}/export`).
4. Build `/analytics` (category & portal Recharts visualizations) and `/alerts`.

### Phase 5: Integration, Accessibility & Responsive Verification — *Agents: `test-engineer` + `frontend-specialist`*
1. Run backend `ruff check . && mypy app && pytest -v` (zero failures).
2. Run frontend `npm run lint && npm run typecheck && npm run build`.
3. Verify live browser E2E flows (375px mobile & 1440px desktop): Register -> Complete Company Vault -> Upload Tender PDF -> Filter MSME Category -> Ask AI Citation Query -> Check Eligibility % -> Generate & Download `.pdf`/`.docx` Bid Packet -> Verify Zero Console/Network Errors.
