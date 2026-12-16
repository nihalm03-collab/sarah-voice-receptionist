import asyncio
import logging
import os
import time
from collections import defaultdict, deque

from fastapi import HTTPException
from pipecat.frames.frames import EndFrame, TTSSpeakFrame

logger = logging.getLogger(__name__)


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


MAX_CONCURRENT_CALLS = _int_env("MAX_CONCURRENT_CALLS", 5)
MAX_CALL_SECONDS = _int_env("MAX_CALL_SECONDS", 600)
IDLE_TIMEOUT_SECONDS = _int_env("IDLE_TIMEOUT_SECONDS", 90)
MAX_CALLS_PER_HOUR_PER_USER = _int_env("MAX_CALLS_PER_HOUR_PER_USER", 30)

LIMIT_MESSAGE = (
    "സ്മൈൽകെയറിലേക്ക് വിളിച്ചതിന് നന്ദി. "
    "Thank you for calling SmileCare. Goodbye."
)


class CallSlots:
    """Counts calls running at the same time."""

    def __init__(self, limit: int):
        self.limit = limit
        self.active = 0

    def try_acquire(self) -> bool:
        if self.active >= self.limit:
            return False
        self.active += 1
        return True

    def release(self) -> None:
        self.active = max(0, self.active - 1)


class CallRate:
    """How many calls one user started in the last hour."""

    def __init__(self, per_hour: int):
        self.per_hour = per_hour
        self._starts: dict[int, deque] = defaultdict(deque)

    def _recent(self, user_id: int) -> deque:
        cutoff = time.monotonic() - 3600
        starts = self._starts[user_id]
        while starts and starts[0] < cutoff:
            starts.popleft()
        return starts

    def check(self, user_id: int) -> None:
        if len(self._recent(user_id)) >= self.per_hour:
            raise HTTPException(
                status_code=429,
                detail="Too many calls started. Please try again later.",
            )

    def record(self, user_id: int) -> None:
        self._recent(user_id).append(time.monotonic())


call_slots = CallSlots(MAX_CONCURRENT_CALLS)
call_rate = CallRate(MAX_CALLS_PER_HOUR_PER_USER)


class CallGuard:
    """Ends a call that runs too long or goes silent, with a goodbye."""

    def __init__(
        self,
        worker,
        max_seconds: float = MAX_CALL_SECONDS,
        idle_seconds: float = IDLE_TIMEOUT_SECONDS,
        check_every: float = 5,
    ):
        self.worker = worker
        self.max_seconds = max_seconds
        self.idle_seconds = idle_seconds
        self.check_every = check_every
        self.started = time.monotonic()
        self.last_activity = self.started

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    async def run(self) -> None:
        while True:
            await asyncio.sleep(self.check_every)
            now = time.monotonic()
            if now - self.started >= self.max_seconds:
                reason = "the maximum call length"
                break
            if now - self.last_activity >= self.idle_seconds:
                reason = "silence"
                break

        logger.info("Ending call because of %s", reason)
        try:
            # The goodbye is queued first, then the end frame, so it plays out.
            await self.worker.queue_frames([TTSSpeakFrame(LIMIT_MESSAGE), EndFrame()])
        except Exception:
            logger.exception("Could not end the call gracefully")
            await self.worker.cancel()