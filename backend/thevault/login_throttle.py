"""Wrong-password limit for the sign-in form (same rules as Bindarr, Arcadarr and Requestarr).

Each client gets ``max_per_client`` wrong passwords within ``window``
seconds; the next one locks that client out for ``lockout`` seconds. A
second, wider limit counts wrong passwords from everyone outside the home
network, so spreading guesses over many addresses doesn't buy more tries:
past ``max_total`` in the window, sign-in closes for everybody outside the
home network until the lockout runs out. Home addresses (``home``) keep
only their own limit, so guesses from the internet never lock the owner out
at home. A correct password clears that client's count.

``begin`` counts a try against its own address as it starts (as if wrong) and
``succeeded`` takes it back, so tries sent at the same moment from one address
can't all get in before any is counted. Only a try found wrong (``wrong``)
counts toward the limit for everyone, so right ones never close sign-in.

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

    def _wait(self, client: str, home: bool, now: float) -> int:
        until = self._locked_until.get(client, 0.0)
        if not home:
            until = max(until, self._all_locked_until)
        return max(0, int(until - now + 0.999))

    def retry_after(self, client: str, home: bool = False) -> int:
        """Seconds until ``client`` may try again; 0 when it may now."""
        now = self._clock()
        with self._lock:
            return self._wait(client, home, now)

    def begin(self, client: str, home: bool = False) -> int:
        """A try starts: 0 when it may go on (it is counted as wrong until
        ``succeeded``), else the seconds to wait. The try past the limit
        is refused and starts the lockout."""
        now = self._clock()
        with self._lock:
            wait = self._wait(client, home, now)
            if wait:
                return wait
            q = self._fails.setdefault(client, deque())
            self._prune(q, now)
            if len(q) >= self.max_per_client:
                self._locked_until[client] = now + self.lockout
                q.clear()
                return int(self.lockout)
            q.append(now)
            self._tidy(client, now)
            return 0

    def wrong(self, client: str, home: bool = False) -> None:
        """The try ``begin`` let through was wrong: it counts toward the
        limit for everyone (outside the home network)."""
        if home:
            return
        now = self._clock()
        with self._lock:
            self._all.append(now)
            self._prune(self._all, now)
            if len(self._all) >= self.max_total:
                self._all_locked_until = now + self.lockout
                self._all.clear()

    def failed(self, client: str, home: bool = False) -> None:
        """A wrong password, counted after the fact (``begin`` already
        counts the tries the sign-in forms make)."""
        now = self._clock()
        with self._lock:
            q = self._fails.setdefault(client, deque())
            q.append(now)
            self._prune(q, now)
            if len(q) >= self.max_per_client:
                self._locked_until[client] = now + self.lockout
                q.clear()
            if not home:
                self._all.append(now)
                self._prune(self._all, now)
                if len(self._all) >= self.max_total:
                    self._all_locked_until = now + self.lockout
                    self._all.clear()
            self._tidy(client, now)

    def _tidy(self, client: str, now: float) -> None:
        for key in [k for k, v in self._fails.items() if not v or now - v[-1] > self.window]:
            if key != client:
                del self._fails[key]
        for key in [k for k, t in self._locked_until.items() if t <= now]:
            del self._locked_until[key]

    def succeeded(self, client: str, home: bool = False) -> None:
        """The password was right: the client's count is cleared."""
        with self._lock:
            self._fails.pop(client, None)
