from app.core.rate_limit import TokenBucketRateLimiter


def test_token_bucket_burst_rejection_and_refill() -> None:
    now = [100.0]
    limiter = TokenBucketRateLimiter(time_fn=lambda: now[0])

    # Burst of 3 succeeds immediately
    for _ in range(3):
        allowed, retry_after = limiter.consume("rag:user1", capacity=3, refill_per_minute=60.0)
        assert allowed is True
        assert retry_after == 0

    # 4th immediate call is rejected with Retry-After >= 1s
    allowed, retry_after = limiter.consume("rag:user1", capacity=3, refill_per_minute=60.0)
    assert allowed is False
    assert retry_after == 1

    # Different caller has isolated bucket
    other_allowed, _ = limiter.consume("rag:user2", capacity=3, refill_per_minute=60.0)
    assert other_allowed is True

    # Advance clock by 2 seconds (at 60/min = 1 token/sec -> 2 tokens refilled)
    now[0] += 2.0
    refilled, _ = limiter.consume("rag:user1", capacity=3, refill_per_minute=60.0)
    assert refilled is True
