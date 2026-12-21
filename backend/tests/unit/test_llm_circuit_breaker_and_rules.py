from typing import Any

import pytest

from app.modules.ask_ai.llm_gateway import (
    CircuitBreakerLlmProvider,
    CircuitOpenError,
    ProviderCircuitBreaker,
)
from app.modules.ask_ai.policy_rules import PolicyRuleDef, match_applicable_rules
from app.modules.ask_ai.vector_repository import VectorChunkMatch


class _FlakyProvider:
    provider_name = "flaky:test"

    def __init__(self, *, should_fail: bool = True) -> None:
        self.should_fail = should_fail
        self.calls = 0

    def generate_structured_answer(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        question: str,
        hits: list[VectorChunkMatch],
        rules: list[Any],
    ) -> dict[str, Any]:
        _ = (system_prompt, user_prompt, question, hits, rules)
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("upstream 503")
        return {"status": "answered", "direct_answer": "ok"}


def test_circuit_breaker_opens_after_threshold_and_recovers() -> None:
    breaker = ProviderCircuitBreaker(failure_threshold=3, recovery_seconds=60.0)
    inner = _FlakyProvider(should_fail=True)
    wrapped = CircuitBreakerLlmProvider(inner, breaker=breaker)

    for _ in range(3):
        with pytest.raises(RuntimeError, match="upstream 503"):
            wrapped.generate_structured_answer(
                system_prompt="s", user_prompt="u", question="q", hits=[], rules=[]
            )
    assert inner.calls == 3
    assert breaker.is_open(inner.provider_name) is True

    # Fourth call short-circuits immediately without hitting upstream
    with pytest.raises(CircuitOpenError):
        wrapped.generate_structured_answer(
            system_prompt="s", user_prompt="u", question="q", hits=[], rules=[]
        )
    assert inner.calls == 3

    # After cooldown expires, a successful call closes the breaker
    assert breaker.is_open(inner.provider_name, now=999999999.0) is False
    inner.should_fail = False
    breaker.record_success(inner.provider_name)
    resp = wrapped.generate_structured_answer(
        system_prompt="s", user_prompt="u", question="q", hits=[], rules=[]
    )
    assert resp["status"] == "answered"
    assert breaker.is_open(inner.provider_name) is False


def test_match_applicable_rules_supports_versioned_db_override() -> None:
    custom = [
        PolicyRuleDef(
            rule_code="STATE-MH-2026",
            title="Maharashtra eTender MSE Circular 2026",
            keywords=("maharashtra", "mse"),
            explanation="Updated 2026 state purchase preference circular.",
            category="MSME",
            source_version="MH-2026.1",
        )
    ]
    matched = match_applicable_rules(
        question="Does Maharashtra MSE exemption apply?",
        hits=[],
        rules_override=custom,
    )
    assert len(matched) == 1
    assert matched[0].rule_code == "STATE-MH-2026"
    assert matched[0].source_version == "MH-2026.1"
