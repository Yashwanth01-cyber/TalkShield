"""In-memory sliding-window rate limiter for single-worker / development use.

IMPORTANT LIMITATION:
This rate limiter stores counters in local process memory and is NOT suitable
for multi-worker or horizontally scaled production deployments. Production
deployments across multiple workers or instances must enforce rate limits in a
shared store (e.g., Redis) or upstream API gateway.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a single rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class InMemorySlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter (single-process only)."""

    def __init__(self, *, max_buckets: int = 10_000) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._max_buckets = max_buckets
        self._lock = threading.Lock()

    def _prune_stale_buckets(self, cutoff: float) -> None:
        stale_keys: list[str] = []
        for bucket_key, entries in self._buckets.items():
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if not entries:
                stale_keys.append(bucket_key)
        for bucket_key in stale_keys:
            del self._buckets[bucket_key]

        while len(self._buckets) >= self._max_buckets:
            oldest_key = min(
                self._buckets,
                key=lambda k: self._buckets[k][0] if self._buckets[k] else float("-inf"),
            )
            del self._buckets[oldest_key]

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        now: float | None = None,
    ) -> RateLimitResult:
        """Record an attempt for key if under limit, or return retry timing."""
        current = now if now is not None else time.monotonic()
        cutoff = current - float(window_seconds)

        with self._lock:
            if key not in self._buckets and len(self._buckets) >= self._max_buckets:
                self._prune_stale_buckets(cutoff)

            entries = self._buckets[key]
            while entries and entries[0] <= cutoff:
                entries.popleft()

            if len(entries) >= limit:
                remaining_wait = max(0.0, entries[0] + float(window_seconds) - current)
                retry_after = min(window_seconds, max(1, math.ceil(remaining_wait)))
                return RateLimitResult(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            entries.append(current)
            remaining = max(0, limit - len(entries))
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=remaining,
                retry_after_seconds=0,
            )

    def clear(self) -> None:
        """Reset all tracked rate-limit buckets."""
        with self._lock:
            self._buckets.clear()
