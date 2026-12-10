"""SlidingWindowRateLimiter boundary test #09."""

from app.core.rate_limit import SlidingWindowRateLimiter

def test_rate_limiter_boundary_09() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=30)
    allowed, remaining = limiter.check('192.0.2.9', now=1000.0)
    assert allowed is True
    assert remaining == 9
