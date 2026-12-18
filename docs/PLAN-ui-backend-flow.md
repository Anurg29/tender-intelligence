# Implementation Plan: End-to-End Frontend–Backend Flow Alignment

**Task:** Audit current frontend screens, backend APIs, and database models on `main` (`3622e0a`) against the **Team Omen Journey Map (Pages 1–6)** and **System Flowchart**, identify every broken link or missing workflow, and plan the complete backend + frontend integration.

**Mode:** PLANNING ONLY (`/plan` + `/backend-architect`) — No source code modified until plan & Socratic questions are approved.

---

## 1. Current Code Audit: Frontend ↔ Backend Parity Check

### What Works Properly Today
- **Auth & Tenant Isolation (RLS):** `/api/v1/auth/register`, `/login`, `/refresh`, `/me`, `/organizations/me` cleanly issue org-scoped JWTs and enforce PostgreSQL RLS (`set_organization_context`).
- **Large PDF Streaming & Per-Document Versioning (`052e38d`):** `POST /api/v1/documents/upload` streams PDFs to Object Storage, deduplicates by SHA-256, embeds chunks with real E5 vectors (`503` on failure instead of zero vectors), and supports `replaces_document_id` so multiple files per tender stay searchable simultaneously.
- **Zero-Friction Upload & Auto-Analysis:** `POST /api/v1/documents/analyze-upload` auto-extracts tender metadata, clauses, GFR 2017 procurement rules, eligibility, BidPacket checklist, and a guarded `ai_brief` without forcing users to enter URLs.
- **Guarded RAG (`Groq / Gemini / Extractive`):** `POST /api/v1/rag/query` enforces input injection/abuse checks, hybrid RRF search, Indian procurement law rules (`GFR-2017-R170`, `PP-MII-ORDER`, etc.), numeric/citation anti-hallucination verification, and accepts `document_version_ids`.

### Gaps & Broken Links Found Between Frontend, Backend, and Team Omen Flow

| # | Area / Screen | What Happens Right Now | What Is Broken / Missing vs. Design Flow |
|---|---|---|---|
| **1** | **Discover (`TendersDiscoveryView.tsx` & `App.tsx`)** | Top bar search filters only the 20 already-loaded items in browser memory; `/api/v1/tenders` lacks text `q`, `district`, `sort`, `saved_only`; `TendersDiscoveryView` renders `suggestions[0].score` as `"% Compatibility"` / `"% Match"`. | **Broken math & missing endpoints:** `reporting_repo.py` returns an unbounded point total (`0–20`, e.g., `9`), NOT a percentage (`9% Match`!). No `Save` button per row, no `Save search`, no `"Sort by closing date"`, and no `"My tenders"` shortlist screen. |
| **2** | **Citation Source Viewer & File Filter (`AskAiView.tsx` & `TenderDetailView.tsx`)** | Backend `RagQueryRequest` supports `document_version_ids: list[UUID]`, and `GET /documents/{id}/download` serves files, **but frontend sends neither**. | Users cannot scope Q&A to selected files (`Current files · 3`) and clicking a citation card does not open a **split-pane / mobile Source Viewer** highlighting clause text at `p. 14` with `"Open original ↗"`. Also missing uncertain OCR/handwriting review indicator on citations. |
| **3** | **Company Proof Files & Rule-by-Rule Eligibility (`Eligibility` tab & `Vault`)** | `evaluate_tender_eligibility` checks only boolean/numeric text columns (`annual_turnover_inr`, `gst_number`, `pan_number`, `past_projects`). | Cannot upload/link actual **Company Proof documents** (e.g., Contractor Registration, Audited Balance Sheet, Work Orders) with clause citations (`Clause 4.4 · p. 16`) and `Pass / Fail / Unknown` + `Add proof` / `View proof` actions (PDF Pages 4 & 6). |
| **4** | **Corrigendum / Amendments & Recheck (`Updates` tab)** | Re-uploading a revised PDF retires old chunks, **but** nothing compares `Original Notice / V1` vs `Approved Amendment / 01` (closing date, min turnover delta) or flags prior Eligibility checks as **out-of-date**. | Missing `Updates` comparison API + UI diff view and automatic **"Recheck eligibility"** trigger (`New Corrigendum` loop in Flowchart + PDF Page 5). |
| **5** | **Bid Decision (`Bid / Hold / No Bid`) & Official Portal Prompt** | No endpoint or table stores the contractor's explicit decision + reason; `TenderDetailView` only has `Save Tender`. | Missing header **`Record decision` / `Review decision`** flow (`Bid`, `Hold`, `No Bid` + reason + confirmation that submission occurs on the official portal). |
| **6** | **Dashboard Return Shortcuts & Demo Mode (`DashboardView.tsx`, `LandingPage.tsx`)** | Dashboard shows static KPI totals and one active tender; Landing page only has Login / Register. | Missing **"Try Demo"** entrypoint (PDF Page 1) and prioritized return-user action queue (changed deadlines, missing proof, finished private uploads linked straight to the target tender tab). |
| **7** | **Tender Workspace Tabs Alignment** | Currently 5 tabs (`Overview`, `Requirements & Bid Maker`, `Eligibility Check`, `Documents`, `Ask AI Q&A`) and sidebar mixes `Bid Builder`, `Ask AI` separately from Tender Context. | Design spec (PDF Pages 3–5 & Flowchart) standardizes an 8-tab Tender Workspace: **`Overview` · `Documents` · `Requirements` · `Ask AI` · `Eligibility` · `Checklist` · `Updates` · `Context`**, plus cleaner sidebar: **`Dashboard` · `Discover` · `My tenders` · `Company` · `Alerts` · `Reports`**. |

---

## 2. Target Architecture & Data Flow

```mermaid
flowchart TD
    Auth["Landing: Sign in / Register / Try Demo"] --> Prof["Company Setup (Now or Later)"]
    Prof --> Dash["Dashboard: Urgent Shortcuts (Changed Deadlines, Missing Proof, Ready Uploads)"]
    Dash --> Disc["Discover Tenders (Server Search, Filters, Save Search, Shortlist)"]
    Dash --> Up["Upload Tender Documents (Duplicate SHA-256 Check, Async/Batched Indexing, OCR Flag)"]
    Disc --> WS["Tender Workspace (Version, Source, Closing Date, Record Decision)"]
    Up --> WS
    WS --> Req["Requirements & Clauses"]
    WS --> AI["Ask AI (Scoped Files + Cited Source Viewer)"]
    WS --> Elig["Eligibility (Pass / Fail / Unknown + Company Proofs)"]
    Req --> Chk["Checklist & Export Report (PDF / DOCX)"]
    Elig --> Chk
    WS --> Ctx["Context (Portal History & Business Insights)"]
    Chk --> Dec["Record Decision (Bid / Hold / No Bid) + Official Portal Prompt"]
    Dec --> Upd["Track Deadlines & Corrigendum Updates"]
    Upd -->|"New Amendment Detected"| WS
```

---

## 3. Proposed Backend Changes (`backend-architect`)

### Phase 1: Database Migrations (`backend/alembic/versions/0009_decisions_proofs_versions.py`)
1. **`tender_decisions` table** (org-scoped with RLS):
   - `id`, `organization_id`, `tender_id` (unique per org+tender), `decision` (`bid` | `hold` | `no_bid`), `reason`, `decided_by_user_id`, `needs_recheck` (`bool`), `last_checked_version_id`, `updated_at`.
2. **`company_proofs` table** (org-scoped with RLS):
   - `id`, `organization_id`, `proof_type` (`turnover_cert` | `work_order` | `contractor_registration` | `gst_cert` | `pan_card` | `udyam_cert` | `iso_cert` | `other`), `title`, `filename`, `storage_path`, `sha256`, `status` (`accepted` | `pending_review` | `rejected`), `valid_until`, `uploaded_by_user_id`, `created_at`.
3. **`saved_searches` table** (org-scoped with RLS):
   - `id`, `organization_id`, `user_id`, `name`, `query_params` (`JSONB`), `alert_enabled` (`bool`), `created_at`.
4. **Amendment metadata on `document_versions` / `tenders`:**
   - Track `document_role` (`notice` | `corrigendum` | `annexure` | `boq`), `needs_recheck` (`bool`), and `diff_summary` (`JSONB`, e.g., old vs new `deadline_at` and `min_turnover_inr`).

### Phase 2: API Contracts & Domain Services

- **Discover Search, Shortlist (`My Tenders`) & Saved Searches (`backend/app/api/v1/tenders.py`):**
  - Enhance `GET /api/v1/tenders` with server-side `q` (title, reference_number, authority ILIKE), `district_city`, `sort` (`closing_soon` | `recent`), and `saved_only: bool` (joins `activity_logs` latest state `tender.saved` vs `tender.dismissed` or a `saved` state).
  - Add `POST /api/v1/tenders/saved-searches` & `GET /api/v1/tenders/saved-searches` (creates alert-backed saved searches for `Save search`).
  - Fix `GET /api/v1/tenders/suggestions` to return normalized eligibility/relevance status (`Pass`, `Review pending`, `Unknown`, `Not checked`) cleanly instead of raw point sums masquerading as `%`.
  - Add **`POST /api/v1/tenders/{tender_id}/decision`** & **`GET /api/v1/tenders/{tender_id}/decision`** (`bid` / `hold` / `no_bid`, reason, official portal check confirmation flag).
- **Document Viewer, File Selection & Corrigendum Updates (`backend/app/api/v1/documents.py`, `tenders.py`):**
  - Return `version_number`, `document_role`, `ocr_confidence` / `needs_ocr_review`, and `current_version_id` in `DocumentOut` (`GET /api/v1/documents?tender_id=...`).
  - Add **`GET /api/v1/documents/{document_id}/excerpt?page=14`** (returns clean page text + neighboring chunk headings/clause snippet so the **Source Viewer** pane renders instantaneously in-app without downloading a 50MB PDF, alongside `"Open original ↗"` streaming `/download#page=14`).
  - Wire `replaces_document_id` + `document_role=corrigendum` into `POST /api/v1/documents/upload` so uploading an amendment automatically extracts changed fields (`deadline_at`, `estimated_value_inr`, `min_turnover`), flips `needs_recheck = true` on prior `eligibility` / `tender_decisions`, and exposes **`GET /api/v1/tenders/{tender_id}/updates`** for the side-by-side **V1 vs Amendment Comparison Table**.
- **Rule-by-Rule Eligibility + Company Proofs (`backend/app/api/v1/organizations.py`, `tenders.py`, `domain/eligibility.py`):**
  - Add **`GET /api/v1/organizations/me/proofs`** & **`POST /api/v1/organizations/me/proofs`** (upload certificate PDF/image to Object Storage).
  - Upgrade `evaluate_tender_eligibility` to inspect extracted PDF clauses (`Clause 4.2 · p. 14`, `Clause 4.3 · p. 15`, `Clause 4.4 · p. 16`) + linked `company_proofs`:
    - Status per rule: **`Pass`** | **`Fail`** | **`Unknown`** (never fake a pass if a required certificate file isn't linked or OCR is pending review; mandatory failure overrides any score).
- **Dashboard Action Queue & Demo Endpoint (`backend/app/api/v1/tenders.py`, `auth.py`):**
  - Add **`GET /api/v1/tenders/action-queue`** returning deep-linked shortcuts for returning users (`changed_deadline` → `updates`, `missing_proof` → `eligibility`, `ready_upload` → `requirements`).
  - Add optional **`POST /api/v1/auth/demo`** provisioning an isolated demo contractor sandbox pre-seeded with MahaTenders/CPPP notices (`DEMO-101`, `DEMO-102`, `DEMO-103`) and sample V1/Corrigendum chunks.

---

## 4. Proposed Frontend Restructuring (`frontend/`)

1. **Navigation (`App.tsx`):**
   - Clean 6-item sidebar matching PDF Page 2: **`Dashboard`** · **`Discover`** · **`My tenders`** · **`Company`** · **`Alerts`** · **`Reports`**.
   - Keep `Upload tender` as a prominent primary button on `Dashboard` & `Discover` (leading into the unified **Tender Workspace**).
2. **`Dashboard` (`DashboardView.tsx`):**
   - Top quick paths: **`Discover tenders`** and **`Upload tender PDF`**.
   - **Urgent Return-User Shortcuts** (Changed deadlines / Corrigenda, Missing eligibility proofs, Analyzed uploads ready for review) — clicking any item opens that exact tender + exact tab!
3. **`Discover` & `My tenders` (`TendersDiscoveryView.tsx` + `MyTendersView.tsx`):**
   - Server-backed search input + filter chips (`State`, `Category`, `Open`, `More filters`, `Clear filters`) + **`Save search`** button.
   - Clean comparison table (`Tender / Source`, `Value / EMD`, `Closes · IST`, `Eligibility: Pass / Fail / Unknown / Review pending`, `Save / Saved` toggle).
   - Preserves active filters and scroll position when returning from Tender Details (`Back`).
4. **Unified 8-Tab Tender Workspace (`TenderDetailView.tsx`):**
   - Persistent Header: Breadcrumb (`My tenders / Ref · Portal`), Title, Authority / Value / Closes · IST, **`Record decision` / `Review decision`** modal trigger.
   - **8 Tabs:**
     1. `Overview` — Key financials, source link, official-portal submission reminder, summary.
     2. `Documents` — Upload new notice or upload amendment (`replaces_document_id`), SHA-256 duplicate notice, OCR/handwriting warning badges.
     3. `Requirements` — Extracted mandatory rules, fees, dates, clickable clauses.
     4. `Ask AI` — Document selector pill (`Current files · N`), Q&A chat, **"I couldn't verify this in the selected documents"** empty-evidence UX, and clickable citations (`NIT.pdf · v1 · p. 14 · clause 4.2 →`) opening the **Source Viewer** panel (desktop split pane / mobile full-screen sheet with `← Back to answer` & `Open original ↗`).
     5. `Eligibility` — Rule-by-rule table (`Mandatory Rule · Clause · Page`, `Required`, `Company Proof`, `Result: Pass / Fail / Unknown`, `View proof` / `Add proof` inline uploader, and **`Run check again →`**).
     6. `Checklist` — Submission paperwork matrix + Bid Packet PDF/DOCX report export.
     7. `Updates` — Banner (`The previous check is out of date`), **V1 vs Amendment diff table**, **`Open Corrigendum · p. 1 ↗`**, and **`Recheck eligibility`** CTA.
     8. `Context` — Portal metadata, sector analytics/notes (kept explicitly separate from mandatory eligibility checks).
5. **Visual System (`styles.css`):**
   - Clean off-white canvas (`#f8fafc`), deep slate/navy sidebar (`#0b2530`), emerald primary actions (`#0f766e`), high-contrast tabular numbers, and responsive mobile stacked cards + bottom nav (PDF Page 6).

---

## 5. Verification Plan

### Automated Verification
- **Backend Tests:** Extend pytest suite with `test_decisions_proofs_corrigendum_flow.py` testing:
  - Server-side `q`, `saved_only`, `saved-searches`
  - `company_proofs` upload & `Pass / Fail / Unknown` eligibility transitions
  - Corrigendum upload (`replaces_document_id`) triggering `needs_recheck` & V1-vs-V2 diff in `/updates`
  - `document_version_ids` filtering in `/rag/query` & `/documents/{id}/excerpt`
  - `Record decision` (`bid` / `hold` / `no_bid`) persistence
- Run:
  ```bash
  cd backend && .venv/bin/ruff check . && .venv/bin/mypy app && .venv/bin/pytest -v
  cd frontend && npm run build
  ```

### Manual End-to-End Flow Verification
1. Walk through `Landing (Demo / Register) → Dashboard → Discover (Search + Save Search + Save Tender) → My Tenders`.
2. Upload Notice PDF V1 → inspect `Requirements`, ask question in `Ask AI` with file scope → click citation → confirm Source Viewer opens Page/Clause cleanly → link proof in `Eligibility` (`Unknown` → `Pass`).
3. Upload Corrigendum PDF replacing V1 → verify `Updates` tab highlights delta + marks Eligibility for recheck → run recheck → export Checklist PDF/DOCX → `Record decision` (`Bid` / `Hold` / `No Bid`).

---

## 6. Socratic Questions Before Implementation

> [!IMPORTANT]
> Please confirm these 3 design decisions before I begin writing code:

1. **Company Proof Acceptance (`Pass` vs `Pending review`):**
   On Team Omen PDF Pages 4 & 6, uploading/linking a company certificate notes *"After approval, rerun the rules"* / *"show Pending review"*. Should newly uploaded company certificates (`company_proofs`) be **auto-accepted immediately** for solo contractors/MSMEs (turning `Unknown` → `Pass` on recheck right away), or require a manual **"Mark Verified / Approve"** toggle inside Company Vault / Proof preview?
2. **Try Demo Mode (`POST /api/v1/auth/demo`):**
   Should **Try Demo** create an isolated sandbox account pre-seeded with the 3 sample tenders (`Road resurfacing in Amravati`, `Drain repairs in Nagpur`, `Footpath works in Akola`) plus sample V1 & Corrigendum PDFs so Q&A, Source Viewer, and Updates work out-of-the-box without registration?
3. **Visual Theme Shift:**
   Should I update `styles.css` to Team Omen's **deep teal/slate + emerald (`#0b2530` / `#0f766e`)** palette and 8-tab Tender Workspace while preserving all existing Bid Builder PDF/DOCX exports and Groq/Gemini AI guardrails?
