"""Per-visitor admission for the public demo: a sliding window of start times per client address.

This is a single-process limiter. It protects one container; it is not a distributed rate limit, and it does not
stop network floods (use the reverse proxy or the hosting provider for those). Memory is bounded: when more than
`max_clients` addresses are tracked, the least recently seen ones are forgotten.
"""

from __future__ import annotations

import math
from collections import OrderedDict, deque
from time import monotonic

from backend.store.store import StoreError


class VisitorLimiter:
    def __init__(self, limit: int, window: float = 600.0, max_clients: int = 10_000) -> None:
        self.limit = limit
        self.window = window
        self.max_clients = max_clients
        self.starts: OrderedDict[str, deque[float]] = OrderedDict()

    def admit(self, client: str, now: float | None = None) -> None:
        moment = monotonic() if now is None else now
        recent = self.starts.pop(client, deque())
        while recent and recent[0] <= moment - self.window:
            recent.popleft()
        if len(recent) >= self.limit:
            self.starts[client] = recent
            raise StoreError("visitor-limit", 429, retry_after=math.ceil(recent[0] + self.window - moment))
        recent.append(moment)
        self.starts[client] = recent
        while len(self.starts) > self.max_clients:
            self.starts.popitem(last=False)
