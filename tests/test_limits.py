import asyncio

import pytest
from fastapi import HTTPException
from pipecat.frames.frames import EndFrame, TTSSpeakFrame

from app.voice.limits import CallGuard, CallRate, CallSlots


def test_slots_stop_at_the_limit_and_free_up():
    slots = CallSlots(2)
    assert slots.try_acquire()
    assert slots.try_acquire()
    assert not slots.try_acquire()
    slots.release()
    assert slots.try_acquire()


def test_release_never_goes_below_zero():
    slots = CallSlots(1)
    slots.release()
    slots.release()
    assert slots.active == 0


def test_rate_limit_is_per_user():
    rate = CallRate(2)
    rate.record(1)
    rate.record(1)
    with pytest.raises(HTTPException) as exc:
        rate.check(1)
    assert exc.value.status_code == 429
    rate.check(2)  # another user is not affected


class FakeWorker:
    def __init__(self):
        self.frames = []
        self.cancelled = False

    async def queue_frames(self, frames):
        self.frames.extend(frames)

    async def cancel(self):
        self.cancelled = True


def test_guard_ends_a_silent_call_with_a_goodbye():
    worker = FakeWorker()
    guard = CallGuard(worker, max_seconds=100, idle_seconds=0.02, check_every=0.01)
    asyncio.run(guard.run())
    assert isinstance(worker.frames[0], TTSSpeakFrame)
    assert isinstance(worker.frames[1], EndFrame)


def test_guard_ends_a_call_that_runs_too_long():
    worker = FakeWorker()
    guard = CallGuard(worker, max_seconds=0.02, idle_seconds=100, check_every=0.01)
    asyncio.run(guard.run())
    assert isinstance(worker.frames[-1], EndFrame)