import json
import re
import threading
import time
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.modules.ask_ai.policy_rules import MatchedComplianceRule
from app.modules.ask_ai.vector_repository import VectorChunkMatch

_STOPWORDS = {
    "what",
    "which",
    "where",
    "when",
    "does",
    "this",
    "that",
    "with",
    "from",
    "have",
    "about",
    "there",
    "tender",
    "required",
    "minimum",
    "company",
}


_TRANSIENT_HTTP_STATUSES = {429, 500, 502, 503, 504}


class CircuitOpenError(RuntimeError):
    """Raised immediately when a provider's circuit breaker is open."""


class ProviderCircuitBreaker:
    """Thread-safe per-provider circuit breaker (consecutive failures + cooldown)."""

    def __init__(self, *, failure_threshold: int = 3, recovery_seconds: float = 60.0) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_seconds = recovery_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}

    def is_open(self, provider_name: str, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        with self._lock:
            opened = self._opened_at.get(provider_name)
            if opened is None:
                return False
            if (ts - opened) >= self._recovery_seconds:
                # Half-open: allow one trial call
                return False
            return True

    def record_success(self, provider_name: str) -> None:
        with self._lock:
            self._failures.pop(provider_name, None)
            self._opened_at.pop(provider_name, None)

    def record_failure(self, provider_name: str, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        with self._lock:
            count = self._failures.get(provider_name, 0) + 1
            self._failures[provider_name] = count
            if count >= self._failure_threshold:
                self._opened_at[provider_name] = ts
                return True
            return False

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._opened_at.clear()


_DEFAULT_BREAKER = ProviderCircuitBreaker(failure_threshold=3, recovery_seconds=60.0)


def reset_circuit_breakers() -> None:
    """Reset the shared LLM provider circuit breaker state (for tests/admin)."""
    _DEFAULT_BREAKER.reset()


def parse_retry_after_seconds(resp: httpx.Response, *, cap: float = 2.0) -> float:
    raw = resp.headers.get("Retry-After", "").strip()
    if raw:
        try:
            return max(0.0, min(cap, float(raw)))
        except ValueError:
            pass
    return 0.5


def _post_with_transient_retry(
    url: str,
    *,
    max_retries: int = 1,
    **kwargs: Any,
) -> httpx.Response:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = httpx.post(url, **kwargs)
            if resp.status_code in _TRANSIENT_HTTP_STATUSES and attempt < max_retries:
                time.sleep(parse_retry_after_seconds(resp))
                continue
            resp.raise_for_status()
            return resp
        except httpx.TimeoutException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(0.5)
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("LLM request failed after retries.")


class CircuitBreakerLlmProvider:
    """Wraps an external LLM provider with per-provider circuit-breaker protection."""

    def __init__(
        self,
        inner: "LlmProviderProtocol",
        breaker: ProviderCircuitBreaker = _DEFAULT_BREAKER,
    ) -> None:
        self._inner = inner
        self._breaker = breaker
        self.provider_name = inner.provider_name

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[MatchedComplianceRule],
    ) -> dict[str, Any]:
        if self._breaker.is_open(self.provider_name):
            raise CircuitOpenError(f"Circuit open for provider {self.provider_name}")
        try:
            result = self._inner.generate_structured_answer(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                question=question,
                hits=hits,
                rules=rules,
            )
            self._breaker.record_success(self.provider_name)
            return result
        except Exception:
            self._breaker.record_failure(self.provider_name)
            raise


class LlmProviderProtocol(Protocol):
    provider_name: str

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[MatchedComplianceRule],
    ) -> dict[str, Any]: ...


class GroqLlmProvider:
    """Groq OpenAI-compatible JSON-mode LLM provider (e.g. llama-3.3-70b-versatile)."""

    def __init__(self, *, api_key: str, model: str = "llama-3.3-70b-versatile") -> None:
        self.provider_name = f"groq:{model}"
        self._api_key = api_key
        self._model = model

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[MatchedComplianceRule],
    ) -> dict[str, Any]:
        _ = (question, hits, rules)
        resp = _post_with_transient_retry(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=30.0,
        )
        content = str(resp.json()["choices"][0]["message"]["content"])
        return dict(json.loads(content))


class GeminiLlmProvider:
    """Google Gemini structured JSON-mode LLM provider."""

    def __init__(self, *, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self.provider_name = f"gemini:{model}"
        self._api_key = api_key
        self._model = model

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[MatchedComplianceRule],
    ) -> dict[str, Any]:
        _ = (question, hits, rules)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        )
        resp = _post_with_transient_retry(
            url,
            params={"key": self._api_key},
            json={
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
            },
            timeout=30.0,
        )
        content = str(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
        return dict(json.loads(content))


class ExtractiveFallbackProvider:
    """Zero-hallucination deterministic fallback when no external LLM key is active."""

    provider_name = "extractive"

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[MatchedComplianceRule],
    ) -> dict[str, Any]:
        _ = (system_prompt, user_prompt)
        q_terms = {
            tok
            for tok in re.findall(r"[a-z0-9]+", question.lower())
            if len(tok) > 2 and tok not in _STOPWORDS
        }
        top_hit = hits[0]
        best_hit = top_hit
        best_overlap = 0
        for hit in hits:
            body_l = hit.content.lower()
            overlap = sum(1 for t in q_terms if t in body_l)
            if overlap > best_overlap:
                best_overlap = overlap
                best_hit = hit

        if q_terms and best_overlap == 0 and top_hit.score < 0.015:
            return {
                "status": "insufficient_evidence",
                "direct_answer": (
                    "Insufficient authorized evidence was found in the indexed tender documents."
                ),
                "summary_points": [],
                "compliance_rules": [],
                "warnings": [],
                "citations": [],
            }

        summary_points = [
            f"Page {h.page_number}: {h.content[:180].strip()}"
            for h in hits[:3]
        ]
        warnings = (
            ["Verify latest addendum/corrigendum version before final bid lock."]
            if any(r.rule_code == "GFR-2017-R173-CORR" for r in rules)
            else []
        )
        return {
            "status": "answered",
            "direct_answer": (
                f"{best_hit.content.strip()} (Source: Page {best_hit.page_number}"
                f"{f', {best_hit.section_path}' if best_hit.section_path else ''})"
            ),
            "summary_points": summary_points,
            "compliance_rules": [
                {
                    "rule_code": r.rule_code,
                    "title": r.title,
                    "applies": r.applies,
                    "explanation": r.explanation,
                }
                for r in rules
            ],
            "warnings": warnings,
            "citations": [
                {
                    "document_version_id": str(h.document_version_id)
                    if h.document_version_id is not None
                    else None,
                    "page_number": h.page_number,
                    "section_path": h.section_path,
                    "quote": h.content[:300],
                }
                for h in hits
            ],
        }


def select_llm_provider(settings: Settings) -> LlmProviderProtocol:
    """Choose primary Groq, Gemini, or Extractive mode based on Settings."""
    return select_llm_provider_chain(settings)[0]


def select_llm_provider_chain(settings: Settings) -> list[LlmProviderProtocol]:
    """Return ordered provider handoff chain ending with ExtractiveFallbackProvider."""
    mode = settings.llm_provider
    groq_key = settings.groq_api_key.strip()
    gemini_key = settings.gemini_api_key.strip()
    chain: list[LlmProviderProtocol] = []

    if mode == "groq" and groq_key:
        chain.append(
            CircuitBreakerLlmProvider(GroqLlmProvider(api_key=groq_key, model=settings.groq_model))
        )
    elif mode == "gemini" and gemini_key:
        chain.append(
            CircuitBreakerLlmProvider(
                GeminiLlmProvider(api_key=gemini_key, model=settings.gemini_model)
            )
        )
    elif mode == "auto":
        if groq_key:
            chain.append(
                CircuitBreakerLlmProvider(
                    GroqLlmProvider(api_key=groq_key, model=settings.groq_model)
                )
            )
        if gemini_key:
            chain.append(
                CircuitBreakerLlmProvider(
                    GeminiLlmProvider(api_key=gemini_key, model=settings.gemini_model)
                )
            )

    chain.append(ExtractiveFallbackProvider())
    return chain
