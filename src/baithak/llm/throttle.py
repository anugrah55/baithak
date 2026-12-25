"""Spaces calls out evenly so the account's rate limit is never reached."""

import asyncio
import time
from collections.abc import Awaitable, Callable


class Throttle:
    def __init__(
        self,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._gap = 60 / per_minute
        self._clock = clock
        self._sleep = sleep
        self._next_at = clock()
        self._line = asyncio.Lock()

    async def wait(self) -> None:
        """Return when it is this caller's turn. Callers leave one at a time, in order."""
        async with self._line:
            while (delay := self._next_at - self._clock()) > 0:
                await self._sleep(delay)
            self._next_at = self._clock() + self._gap

    def pause(self, seconds: float) -> None:
        """Hold everyone back, because the service's limit is shared by the whole account."""
        self._next_at = max(self._next_at, self._clock() + seconds)
