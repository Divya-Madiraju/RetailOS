"""SlidingWindowRateLimiter boundary test #04."""

from app.core.rate_limit import SlidingWindowRateLimiter

def test_rate_limiter_boundary_04() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=30)
    allowed, remaining = limiter.check('192.0.2.4', now=1000.0)
    assert allowed is True
    assert remaining == 4
