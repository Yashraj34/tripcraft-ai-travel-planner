"""Privacy-aware structured diagnostics and process-local rate limiting."""
from collections import deque
from threading import Lock
import json
import logging
import time
from uuid import uuid4

logger = logging.getLogger("tripcraft")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

def request_id():
    return uuid4().hex[:12]

def millis(start):
    return round((time.perf_counter() - start) * 1000, 1)

def event(name, *, rid, status, duration_ms=0, **fields):
    # Callers supply only metadata, never prompts, API keys or tool argument text.
    logger.info(json.dumps({"event":name,"request_id":rid,"status":status,
                            "duration_ms":duration_ms,**fields}))

class RateLimiter:
    """Sliding window per Python process, not a distributed rate limiter or auth."""
    def __init__(self, limit, seconds, clock=time.monotonic):
        self.limit, self.seconds, self.clock = limit, seconds, clock
        self._times = deque()
        self._lock = Lock()

    def allow(self):
        with self._lock:
            now = self.clock()
            while self._times and now - self._times[0] >= self.seconds:
                self._times.popleft()
            if len(self._times) >= self.limit:
                return False
            self._times.append(now)
            return True
