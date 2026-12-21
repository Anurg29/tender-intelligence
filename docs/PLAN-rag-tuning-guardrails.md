# Plan: User-Input Guardrails, Token-Bucket Rate Limiting & Anti-Hallucination RAG Tuning

> **Mode:** Planning Only (no code changes yet).  
> **Project Type:** `BACKEND` (FastAPI + PostgreSQL/pgvector + Gemini AI Agent Pipeline)  
> **Primary Agents & Skills:** `ai-agents-architect`, `backend-specialist`, `security-auditor`, `test-engineer`  
> **Supersedes / Extends:** [`docs/PLAN-ai-agent-guardrails.md`](./PLAN-ai-agent-guardrails.md)

---

## 1. Overview & Architectural Rationale

This plan addresses two production requirements together:

1. **User-Input Guardrails + Token-Bucket Rate Limiting:** Harden every user entry point (`POST /api/v1/rag/query`, PDF uploads, and auth/API forms) against prompt injection, `<evidence>` XML-tag breakout, off-topic Gemini quota drain, spoofed/encrypted PDFs, and burst abuse.
   - **Why Token Bucket (`capacity` + `refill_rate`) is the right choice here:** Unlike a rigid fixed-window counter, an in-memory Token Bucket lets a legitimate user click 3–5 quick tender questions in a burst while smoothly capping sustained throughput below Gemini's Free-Tier limits (**100 RPM / 1,000 RPD / 30,000 TPM**) with zero Redis dependency on Render's single-instance Free tier.
2. **Zero-Hallucination RAG Tuning ("How to Tune RAG for Proper, Structured Tender Answers"):**
   - **Key Architecture Truth:** On Google AI Studio (`GEMINI_API_KEY` Free Tier), standalone supervised fine-tuning is **not available** (Gemini SFT is hosted on **Google Cloud Vertex AI** using LoRA). More importantly, **fine-tuning an LLM alone does not stop RAG hallucinations**—it teaches output formatting/style, while factual grounding comes from **Retrieval + Reranking + Relevance Gates + Few-Shot Grounded Prompting + Fail-Closed Output Verification**.
   - **2-Track Strategy:**
     - **Track A (Immediate, \$0 extra infra, runs on Render Free):** Retrieval cosine threshold + keyword/semantic reranking + few-shot structured Indian tender prompt tuning (`Turnover`, `EMD`, `MSME`, `Experience`, `Deadline`, `Required Docs`) + stricter claim-level output verification + a golden Q&A evaluation suite (`eval_rag.py`).
     - **Track B (Optional Future Upgrade on GCP Vertex AI):** Export verified `(question, <evidence>, structured JSON)` pairs into Vertex AI SFT JSONL to LoRA-tune `gemini-3.5-flash-lite` once moved onto paid GCP billing.

---

## 2. Target Architecture

```text
User Request (Q&A / Upload)
  │
  ▼ [Gate 1: In-Memory Token Bucket] ──(tokens == 0)──► 429 Too Many Requests + Retry-After
  │
  ▼ [Gate 2: Input Guardrail & Sanitizer]
  ├── Strip zero-width/control chars & escape XML tags (<evidence>, </evidence>, <procurement_rules>)
  ├── Block prompt-injection, roleplay/base64 jailbreaks, and off-topic non-tender prompts
  └── Redact accidental secrets & Indian PII (Aadhaar, PAN, phone, API keys) before Gemini
  │
  ▼ [Gate 3: Retrieval & Relevance Cutoff (No-Evidence Abstention)]
  ├── `hybrid_search_rrf` + compute per-chunk cosine similarity (`1 - (embedding <=> query_vec)`)
  ├── Reject chunks below `min_cosine_similarity` unless strong FTS keyword hit
  └── Rerank top candidates by clause density (Turnover/EMD/MSME/Deadline signals)
  │
  ▼ [Gate 4: Few-Shot Tuned Gemini Synthesis (`gemini-3.5-flash-lite`)]
  ├── Grounded Indian Procurement Few-Shot examples inside `<examples>` (style only, never facts)
  └── Strict JSON output: Direct Answer, Turnover/EMD/Deadline/MSME bullets, Rules, Warnings, Citations
  │
  ▼ [Gate 5: Fail-Closed Output Verifier]
  ├── Verify schema + `(document_version_id, page_number)` provenance + quote substring match
  └── Verify numbers, dates, and statutory claims against `<evidence>` ──(mismatch)──► Abstain
```

---

## 3. Success Criteria (Measurable)

| Metric | Target |
| --- | --- |
| Prompt-injection & `<evidence>` tag-breakout block rate | **100%** blocked pre-embedding (0 Gemini calls spent) |
| Off-topic query rejection rate (non-procurement chat) | **>= 95%** blocked pre-embedding with `off_topic_scope_blocked` |
| Hallucinated numbers / fake page citations in golden eval | **0%** (fail-closed -> `insufficient_evidence`) |
| Golden Indian Tender Q&A Eval pass rate (25+ test queries) | **>= 90%** exact structured answer + valid citation |
| Spoofed / encrypted PDF handling | **100%** rejected cleanly with HTTP `422` (no `500` crash) |
| Burst protection (Token Bucket) | Bursts up to bucket capacity allowed; excess returns `429` + `Retry-After` |

---

## 4. Tech Stack & Rationale

- **Input & Output Guardrails:** Pure Python (`re`, `unicodedata`, Pydantic v2) — deterministic, < 2 ms latency, zero ML memory overhead on Render 512 MB Free tier.
- **Token Bucket Limiter:** Thread-safe Python `threading.Lock` + `time.monotonic()` dict keyed by `(scope, user_id_or_ip)` — swaps cleanly to Redis later via a small `RateLimiterProtocol` interface.
- **RAG Retrieval & Reranking:** PostgreSQL `pgvector` cosine similarity + `ts_rank_cd` FTS + lightweight deterministic procurement-clause reranker (zero extra PyTorch RAM).
- **LLM & Embeddings:** `gemini-3.5-flash-lite` (generation with few-shot structured prompt) + `gemini-embedding-001` (768-dim).
- **Evaluation Harness:** Offline Python script (`backend/scripts/eval_rag.py`) + `pytest` golden regression suite (`backend/tests/unit/` & `integration/`).

---

## 5. Planned File Structure

```text
backend/
├── app/
│   ├── core/
│   │   ├── config.py                 # Rate-limit & retrieval threshold settings
│   │   └── rate_limit.py             # [NEW] Thread-safe TokenBucketRateLimiter + FastAPI dependency
│   ├── agents/
│   │   ├── guardrails.py             # Expanded input sanitizer, XML-escape, PII redaction, quote/date verifier
│   │   ├── prompts.py                # Few-shot tuned Indian Tender system prompt + escaped <evidence> builder
│   │   └── orchestrator.py           # Relevance cutoff gate + tuned structured response pipeline
│   ├── repositories/
│   │   └── vector_repo.py            # Return raw cosine_similarity alongside rrf_score for threshold gating
│   ├── workers/
│   │   └── pdf_indexer.py            # %PDF- magic-byte check, encrypted/corrupt PDF 422 guard, chunk sanitizer
│   └── api/v1/
│       ├── rag.py                    # Apply Token Bucket dependency + retrieval relevance cutoff
│       ├── documents.py              # Apply Token Bucket dependency on /upload & /analyze-upload
│       └── auth.py                   # Apply Token Bucket dependency on /login, /register, /forgot-password
├── scripts/
│   ├── eval_rag.py                   # [NEW] Golden Tender Q&A benchmark (accuracy, citation & abstention score)
│   └── export_vertex_sft.py          # [NEW] Optional Vertex AI JSONL dataset exporter from golden/logged Q&A
└── tests/
    ├── unit/
    │   ├── test_guardrails.py        # [NEW] Injection, XML escape, PII, off-topic, quote/number verification
    │   └── test_rate_limit.py        # [NEW] Token bucket burst, refill, exhaustion, 429 Retry-After
    └── integration/
        └── test_agent_guardrails_and_llm_api.py  # End-to-end 429, 422 bad PDF, and abstention checks
```

---

## 6. Task Breakdown

### Phase 1: Token-Bucket Rate Limiter (`backend-specialist` + `security-auditor`)
- **Task 1.1 (`rate_limit.py` + `config.py`):**
  - *Description:* Implement thread-safe `TokenBucket` (`capacity`, `refill_per_second`, `consume() -> (allowed, retry_after_sec)`) and FastAPI dependency factory `rate_limit(scope, capacity, refill_per_minute)` keying by authenticated `user_id` or client IP (`X-Forwarded-For` aware for Render proxy).
  - *INPUT -> OUTPUT -> VERIFY:* Requests within burst pass; excess requests get HTTP `429` with `Retry-After` header -> unit test with monotonic clock fake passes.

### Phase 2: User-Input & Upload Guardrails (`security-auditor` + `ai-agents-architect`)
- **Task 2.1 (`guardrails.py` + `prompts.py`):**
  - *Description:* Normalize Unicode / strip control & zero-width chars; neutralize `<evidence>` / `</evidence>` / `<procurement_rules>` tags inside user `question` and extracted PDF chunks; expand jailbreak/roleplay/base64 detection; add procurement domain scope check (`off_topic_scope_blocked` for non-tender prompts unless tender-context keywords or clear question over active tender); redact Indian PII (Aadhaar 12-digit, PAN, Indian mobile `+91`/10-digit, API keys).
  - *INPUT -> OUTPUT -> VERIFY:* Adversarial strings & PII inputs -> blocked (`allowed=False`) or sanitized (`[REDACTED_PII]`) -> `test_guardrails.py` passes 100%.
- **Task 2.2 (`pdf_indexer.py` + `documents.py`):**
  - *Description:* Validate `%PDF-` magic header on streamed temp file, catch PyMuPDF encrypted/corrupt PDF errors cleanly as `NoExtractableTextError` / `InvalidPdfError` (HTTP `422`), add configurable max-page limit (`max_pdf_pages`, e.g. 500 on Render Free), and scrub control/XML tags from PDF chunk text.
  - *INPUT -> OUTPUT -> VERIFY:* Renamed `.txt`/`.html` or password-protected PDF -> HTTP `422` (no `500` crash) -> integration test passes.
- **Task 2.3 (Wire Rate Limits on API Routes):**
  - *Description:* Attach Token Bucket dependencies to `/rag/query` (e.g. burst `5`, refill `15/min`), `/documents/analyze-upload` & `/documents/upload` (burst `3`, refill `6/min`), and `/auth/login`, `/auth/register`, `/auth/forgot-password` (burst `5`, refill `10/min` by IP).
  - *INPUT -> OUTPUT -> VERIFY:* Burst beyond capacity returns HTTP `429` -> integration test verifies `429` + `Retry-After`.

### Phase 3: Zero-Hallucination RAG Tuning (`ai-agents-architect` + `test-engineer`)
- **Task 3.1 (Cosine Relevance Gate & Clause Reranker in `vector_repo.py` + `rag.py`):**
  - *Description:* Expose raw `cosine_similarity` (`1 - (embedding <=> query_vec)`) alongside `rrf_score` on `VectorChunkMatch`; drop low-relevance noise chunks below `min_cosine_similarity` (configurable, e.g. `0.32` when no keyword hit); boost chunks matching asked clause attributes (e.g., `turnover`, `emd`, `msme`, `deadline`, `experience`, `certificate`) before slicing `hits[:max_citations]`.
  - *INPUT -> OUTPUT -> VERIFY:* Unrelated question on a tender PDF -> `hits` filtered out -> immediate `insufficient_evidence` abstention without calling Gemini.
- **Task 3.2 (Few-Shot Grounded Prompt Tuning + Stricter Output Verifier in `prompts.py` & `guardrails.py`):**
  - *Description:* Add 2 compact Indian procurement few-shot examples in `TENDER_GUARD_SYSTEM_PROMPT` demonstrating exact formatting (`Direct Answer` with INR Lakhs/Crores + MSME nuance + `Abstention` when clause missing). Strengthen `verify_grounded_output` to verify that cited `quote` substrings (normalized whitespace) actually appear in the matched chunk and check dates/percentages against `<evidence>`.
  - *INPUT -> OUTPUT -> VERIFY:* Fabricated quote or invented date/number from LLM -> rejected fail-closed (`invalid_quote_blocked` / `ungrounded_numeric_claim`) -> unit & integration tests pass.
- **Task 3.3 (Golden Tender Q&A Evaluation & Optional Vertex AI SFT Exporter):**
  - *Description:* Build `backend/scripts/eval_rag.py` with 20–30 curated Indian tender test questions (including unanswerable trap questions, MSME exemption clauses, turnover thresholds, and corrigendum overrides) to score answer precision, citation accuracy, and abstention accuracy. Add `backend/scripts/export_vertex_sft.py` documenting & generating Vertex AI JSONL (`contents` format) if you later choose paid Vertex AI LoRA fine-tuning of `gemini-3.5-flash-lite`.
  - *INPUT -> OUTPUT -> VERIFY:* Running `eval_rag.py` outputs precision, citation match %, and abstention % report (>= 90% target).

---

## 7. How You Fine-Tune / Tune RAG Step-by-Step (Practical Workflow)

1. **Collect 25–50 Real Questions + Ground-Truth Pages** from your uploaded Maharashtra/GeM/NHAI PDFs (include 5–10 trick questions whose answers are *not* in the PDF).
2. **Measure Baseline First** using `eval_rag.py` (track: *Correct Answer %*, *Valid Citation %*, *Correct Abstention %*).
3. **Tune Retrieval Before Touching the LLM:** Adjust chunk size (`900` chars), `min_cosine_similarity` cutoff, and clause reranking until the right page appears in `top_5` >= 95% of the time.
4. **Tune Prompt Few-Shots + Output Verifier:** Add failing edge-case examples (e.g., INR conversion mistakes or MSME EMD waiver nuances) to `prompts.py` and re-run `eval_rag.py`.
5. **(Optional Later — Only If Needed on GCP Vertex AI):** Run `export_vertex_sft.py` on 100+ verified golden examples, upload JSONL to Google Cloud Storage, launch a Vertex AI LoRA fine-tuning job on `gemini-3.5-flash-lite`, and point `GEMINI_MODEL` to the tuned endpoint.

---

## 8. Phase X: Final Verification Checklist

- [ ] `cd backend && .venv/bin/ruff check .` passes with 0 errors
- [ ] `cd backend && .venv/bin/mypy app` passes (`strict = true`, 0 issues)
- [ ] `cd backend && .venv/bin/pytest -v` passes all unit & integration tests (including `test_guardrails.py` & `test_rate_limit.py`)
- [ ] `eval_rag.py` achieves >= 90% golden accuracy and **0%** ungrounded numeric/citation hallucinations
- [ ] Render Free deploy health check `GET /api/v1/health` returns `200 OK` with no RAM regressions
