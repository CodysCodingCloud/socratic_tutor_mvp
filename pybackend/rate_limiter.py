from __future__ import annotations

from collections import deque
from time import monotonic

MINUTE_SECONDS = 60.0


# TODO: implement exponential backoff if needed?
class RateLimiter:
    """Limit requests to the OpenAI-compatible provider by RPM."""

    def __init__(self, requests_per_minute: int = 40) -> None:
        if requests_per_minute <= 0:
            raise ValueError("requests_per_minute must be greater than zero")

        self._limit = requests_per_minute
        self._timestamps: deque[float] = deque()

    def allow(self) -> bool:
        """Return True and record one request if a request can be made, or return False."""
        now = monotonic()
        self._discard_old(now)

        if len(self._timestamps) >= self._limit:
            return False

        self._timestamps.append(now)
        return True

    # NOTE: may not be necessary? It's only used for logging rn.
    def retry_after(self) -> float:
        """Return the seconds until the next request is allowed."""
        now = monotonic()
        self._discard_old(now)

        if len(self._timestamps) < self._limit:
            return 0.0

        return self._timestamps[0] + MINUTE_SECONDS - now

    def used(self) -> int:
        """Return the number of requests in the current window."""
        self._discard_old(monotonic())
        return len(self._timestamps)

    def _discard_old(self, now: float) -> None:
        cutoff = now - MINUTE_SECONDS
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()
