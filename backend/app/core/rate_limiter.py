import asyncio
import time
from app.core.config import RATE_LIMIT_SECONDS


class NSERateLimiter:
    """Async-safe rate limiter mirroring NseKit-MCP's 0.35s NSE-safe delay."""

    def __init__(self, min_interval: float = RATE_LIMIT_SECONDS) -> None:
        self._min_interval = min_interval
        self._last_call: float = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self._min_interval:
                await asyncio.sleep(self._min_interval - elapsed)
            self._last_call = time.monotonic()


rate_limiter = NSERateLimiter()
