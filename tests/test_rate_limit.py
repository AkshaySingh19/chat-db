"""Tests for the in-memory sliding-window rate limiter."""

from app.rate_limit import SlidingWindowLimiter


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now


def test_limiter_allows_up_to_the_limit_then_blocks():
    limiter = SlidingWindowLimiter(2, 60, clock=FakeClock())

    assert limiter.allow("a") is True
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False
    assert limiter.allow("b") is True


def test_limiter_allows_again_after_the_window_passes():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(2, 60, clock=clock)

    limiter.allow("a")
    limiter.allow("a")
    clock.now += 59
    assert limiter.allow("a") is False
    clock.now += 1
    assert limiter.allow("a") is True


def test_limiter_keeps_the_oldest_hits_from_sliding_forever():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(2, 60, clock=clock)

    limiter.allow("a")
    clock.now += 30
    limiter.allow("a")
    clock.now += 31
    # The first hit is older than 60 s, the second is still inside the window.
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False


def test_limiter_reset_clears_all_records():
    limiter = SlidingWindowLimiter(1, 60, clock=FakeClock())

    assert limiter.allow("a") is True
    assert limiter.allow("a") is False
    limiter.reset()
    assert limiter.allow("a") is True


def test_limiter_evicts_expired_keys_when_cache_grows():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(1, 60, clock=clock)

    for i in range(1005):
        limiter.allow(f"old-{i}")
    clock.now += 61
    limiter.allow("fresh")

    assert list(limiter._hits.keys()) == ["fresh"]
