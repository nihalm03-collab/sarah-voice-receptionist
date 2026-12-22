"""TranscriptWriter: call turns are saved in order, off the event loop.

No database: the save function is a fake that records calls (and can be slow or fail).
"""
import asyncio
import threading
import time

from app.voice.transcript import TranscriptWriter


class FakeStore:
    def __init__(self, delay=0.0, fail_on=None):
        self.saved = []
        self.threads = set()
        self.delay = delay
        self.fail_on = fail_on

    def save(self, session_id, role, content):
        self.threads.add(threading.get_ident())
        time.sleep(self.delay)  # a slow SQLite commit
        if content == self.fail_on:
            raise RuntimeError("database is locked")
        self.saved.append((session_id, role, content))


def test_turns_are_saved_in_order_and_off_the_loop():
    store = FakeStore(delay=0.01)

    async def scenario():
        loop_thread = threading.get_ident()
        writer = TranscriptWriter("pc-1", save=store.save)
        for i in range(5):
            writer.add("user", f"u{i}")
            writer.add("assistant", f"a{i}")
        await writer.close()
        return loop_thread

    loop_thread = asyncio.run(scenario())
    assert [c for _, _, c in store.saved] == [x for i in range(5) for x in (f"u{i}", f"a{i}")]
    assert all(s == "pc-1" for s, _, _ in store.saved)
    assert loop_thread not in store.threads  # never ran on the event loop thread


def test_add_returns_immediately_while_a_save_is_slow():
    store = FakeStore(delay=0.3)

    async def scenario():
        writer = TranscriptWriter("pc-1", save=store.save)
        writer.add("user", "first")
        await asyncio.sleep(0.02)  # the slow save is now running in a thread

        ticks = 0
        started = time.perf_counter()
        writer.add("assistant", "second")
        add_took = time.perf_counter() - started
        while time.perf_counter() - started < 0.15:  # the loop keeps serving other work
            await asyncio.sleep(0.01)
            ticks += 1
        await writer.close()
        return add_took, ticks

    add_took, ticks = asyncio.run(scenario())
    assert add_took < 0.01
    assert ticks >= 5
    assert [c for _, _, c in store.saved] == ["first", "second"]


def test_a_failed_save_does_not_stop_later_turns():
    store = FakeStore(fail_on="bad")

    async def scenario():
        writer = TranscriptWriter("pc-1", save=store.save)
        writer.add("user", "one")
        writer.add("user", "bad")
        writer.add("assistant", "two")
        await writer.close()

    asyncio.run(scenario())
    assert [c for _, _, c in store.saved] == ["one", "two"]


def test_close_waits_for_pending_turns():
    store = FakeStore(delay=0.05)

    async def scenario():
        writer = TranscriptWriter("pc-1", save=store.save)
        for i in range(3):
            writer.add("user", str(i))
        await writer.close()
        return list(store.saved)

    assert len(asyncio.run(scenario())) == 3


def test_close_gives_up_after_the_timeout():
    store = FakeStore(delay=0.5)

    async def scenario():
        writer = TranscriptWriter("pc-1", save=store.save)
        writer.add("user", "slow")
        writer.add("user", "never")
        started = time.perf_counter()
        await writer.close(timeout=0.1)
        return time.perf_counter() - started

    assert asyncio.run(scenario()) < 0.4


def test_turns_added_after_close_are_ignored():
    store = FakeStore()

    async def scenario():
        writer = TranscriptWriter("pc-1", save=store.save)
        await writer.close()
        writer.add("user", "late")
        await asyncio.sleep(0.01)

    asyncio.run(scenario())
    assert store.saved == []


def test_close_is_safe_to_call_twice():
    async def scenario():
        writer = TranscriptWriter("pc-1", save=FakeStore().save)
        await writer.close()
        await writer.close()

    asyncio.run(scenario())
