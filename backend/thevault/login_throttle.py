"""Wrong-password limit for the sign-in form (same rules as Bindarr, Arcadarr and Requestarr).

Each client gets ``max_per_client`` wrong passwords within ``window``
seconds; the next one locks that client out for ``lockout`` seconds. A
second, wider limit counts wrong passwords from everyone, so spreading
guesses over many addresses doesn't buy more tries: past ``max_total`` in
the window, sign-in closes for everybody until the lockout runs out. A
correct password clears that client's count.

State lives in memory (``app.state.login_throttle``); a restart forgets it.
"""

from __future__ import annotations

import time
from collections import deque
from threading import Lock

MAX_PER_CLIENT = 5
MAX_TOTAL = 20
WINDOW_SECONDS = 15 * 60
LOCKOUT_SECONDS = 15 * 60


class LoginThrottle:
    def __init__(
        self,
        *,
        max_per_client: int = MAX_PER_CLIENT,
        max_total: int = MAX_TOTAL,
        window: float = WINDOW_SECONDS,
        lockout: float = LOCKOUT_SECONDS,
        clock=time.monotonic,
    ) -> None:
        self.max_per_client = max_per_client
        self.max_total = max_total
        self.window = window
        self.lockout = lockout
        self._clock = clock
        self._fails: dict[str, deque[float]] = {}
        self._all: deque[float] = deque()
        self._locked_until: dict[str, float] = {}
        self._all_locked_until = 0.0
        self._lock = Lock()

    def _prune(self, q: deque[float], now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def retry_after(self, client: str) -> int:
        """Seconds until ``client`` may try again; 0 when it may now."""
        now = self._clock()
        with self._lock:
            until = max(self._locked_until.get(client, 0.0), self._all_locked_until)
            return max(0, int(until - now + 0.999))

    def failed(self, client: str) -> None:
        now = self._clock()
        with self._lock:
            q = self._fails.setdefault(client, deque())
            q.append(now)
            self._prune(q, now)
            if len(q) >= self.max_per_client:
                self._locked_until[client] = now + self.lockout
                q.clear()
            self._all.append(now)
            self._prune(self._all, now)
            if len(self._all) >= self.max_total:
                self._all_locked_until = now + self.lockout
                self._all.clear()
            for key in [k for k, v in self._fails.items() if not v or now - v[-1] > self.window]:
                if key != client:
                    del self._fails[key]
            for key in [k for k, t in self._locked_until.items() if t <= now]:
                del self._locked_until[key]

    def succeeded(self, client: str) -> None:
        with self._lock:
            self._fails.pop(client, None)
