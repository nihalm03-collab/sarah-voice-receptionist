"""Regression tests for the /api/offer call-limit bypass (audit V2).

No real WebRTC and no network: the Pipecat request handler and the bot are faked.
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException

import app.api.routes.webrtc as webrtc
import app.voice.bot as bot
from app.voice.limits import CallRate, CallSlots


class FakeHandler:
    """Mimics SmallWebRTCRequestHandler: a known pc_id is renegotiated, anything
    else (including a made-up pc_id) creates a brand-new connection and runs the callback."""

    def __init__(self):
        self._pcs_map = {}
        self._n = 0

    async def handle_web_request(self, request, webrtc_connection_callback):
        pc_id = getattr(request, "pc_id", None)
        if pc_id and pc_id in self._pcs_map:
            return {"pc_id": pc_id, "sdp": "answer", "type": "answer"}
        self._n += 1
        conn = FakeConnection(f"pc-{self._n}", self)
        try:
            await webrtc_connection_callback(conn)
        except Exception:
            pass  # Pipecat logs and swallows callback errors
        self._pcs_map[conn.pc_id] = conn
        return {"pc_id": conn.pc_id, "sdp": "answer", "type": "answer"}


class FakeConnection:
    def __init__(self, pc_id, handler):
        self.pc_id = pc_id
        self.handler = handler
        self.disconnected = False
        self._handlers = {"closed": []}

    def event_handler(self, name):
        def decorator(fn):
            self._handlers[name].append(fn)
            return fn
        return decorator

    async def disconnect(self):
        self.disconnected = True
        self.handler._pcs_map.pop(self.pc_id, None)
        for fn in self._handlers["closed"]:
            await fn(self)


class RacingHandler(FakeHandler):
    """The pc_id is known when /api/offer checks it, then the connection closes
    before the handler runs, so Pipecat creates a new connection."""

    async def handle_web_request(self, request, webrtc_connection_callback):
        closing = self._pcs_map.get(getattr(request, "pc_id", None))
        if closing is not None:
            await closing.disconnect()  # pops it from the map and fires "closed"
        return await super().handle_web_request(request, webrtc_connection_callback)


@pytest.fixture
def env(monkeypatch):
    handler = FakeHandler()
    slots = CallSlots(2)
    rate = CallRate(3)
    ran = []

    async def fake_run_bot(connection, slot_acquired=True):
        ran.append((connection.pc_id, slot_acquired))
        if slot_acquired:
            slots.release()

    monkeypatch.setattr(webrtc, "webrtc_handler", handler)
    monkeypatch.setattr(webrtc, "call_slots", slots)
    monkeypatch.setattr(webrtc, "call_rate", rate)
    monkeypatch.setattr(webrtc, "run_bot", fake_run_bot)
    return SimpleNamespace(handler=handler, slots=slots, rate=rate, ran=ran)


def post_offer(pc_id=None, user_id=1):
    request = SimpleNamespace(pc_id=pc_id, sdp="offer", type="offer", restart_pc=False)
    background = BackgroundTasks()
    user = SimpleNamespace(id=user_id)
    result = asyncio.run(webrtc.offer(request, background, user))
    return result, background


def test_new_call_takes_a_slot_and_records_rate(env):
    result, _ = post_offer()
    assert env.slots.active == 1
    assert len(env.rate._recent(1)) == 1
    assert result["pc_id"] == "pc-1"


def test_renegotiation_with_known_pc_id_takes_no_second_slot(env):
    first, _ = post_offer()
    second, _ = post_offer(pc_id=first["pc_id"])
    assert second["pc_id"] == first["pc_id"]
    assert env.slots.active == 1
    assert len(env.rate._recent(1)) == 1


def test_fake_pc_id_cannot_bypass_the_slot_limit(env):
    post_offer()
    post_offer()
    assert env.slots.active == 2
    with pytest.raises(HTTPException) as exc:
        post_offer(pc_id="made-up")
    assert exc.value.status_code == 503
    assert env.slots.active == 2
    assert len(env.handler._pcs_map) == 2


def test_fake_pc_id_cannot_bypass_the_hourly_limit(env):
    for _ in range(3):
        env.slots.release()  # keep slots free so only the rate limit can trip
        post_offer()
    with pytest.raises(HTTPException) as exc:
        post_offer(pc_id="made-up")
    assert exc.value.status_code == 429


def test_hourly_limit_still_applies_to_plain_new_calls(env):
    for _ in range(3):
        env.slots.release()
        post_offer()
    with pytest.raises(HTTPException) as exc:
        post_offer()
    assert exc.value.status_code == 429


def test_run_bot_releases_only_an_acquired_slot(monkeypatch):
    slots = CallSlots(5)
    monkeypatch.setattr(bot, "call_slots", slots)

    async def fake_call(connection):
        return None

    monkeypatch.setattr(bot, "_run_call", fake_call)
    conn = SimpleNamespace(pc_id="x")

    slots.active = 2  # two other calls are running
    asyncio.run(bot.run_bot(conn, slot_acquired=False))
    assert slots.active == 2  # a call that never took a slot must not free one

    asyncio.run(bot.run_bot(conn, slot_acquired=True))
    assert slots.active == 1


def test_run_bot_releases_slot_even_when_the_call_crashes(monkeypatch):
    slots = CallSlots(5)
    slots.active = 1
    monkeypatch.setattr(bot, "call_slots", slots)

    async def boom(connection):
        raise RuntimeError("provider down")

    monkeypatch.setattr(bot, "_run_call", boom)
    with pytest.raises(RuntimeError):
        asyncio.run(bot.run_bot(SimpleNamespace(pc_id="x"), slot_acquired=True))
    assert slots.active == 0


def test_connection_closing_mid_renegotiation_still_takes_a_slot(env, monkeypatch):
    racing = RacingHandler()
    monkeypatch.setattr(webrtc, "webrtc_handler", racing)
    first, _ = post_offer()
    assert env.slots.active == 1
    post_offer(pc_id=first["pc_id"])  # becomes a brand-new call
    assert env.slots.active == 2
    assert len(env.rate._recent(1)) == 2
    assert [slot for _, slot in env.ran] == []  # background tasks not run yet


def test_connection_closing_mid_renegotiation_is_rejected_when_full(env, monkeypatch):
    racing = RacingHandler()
    monkeypatch.setattr(webrtc, "webrtc_handler", racing)
    first, _ = post_offer()
    post_offer()
    assert env.slots.active == 2
    with pytest.raises(HTTPException) as exc:
        post_offer(pc_id=first["pc_id"])
    assert exc.value.status_code == 503
    assert env.slots.active == 2
    new_conn = racing._pcs_map.get("pc-3")
    assert new_conn is None  # the extra connection was disconnected


def test_bot_runs_with_slot_flag_and_frees_it_at_the_end(env):
    _, background = post_offer()
    assert env.slots.active == 1
    asyncio.run(background())
    assert env.ran == [("pc-1", True)]
    assert env.slots.active == 0


def test_slot_is_released_once_when_the_handler_fails(env, monkeypatch):
    async def failing(request, webrtc_connection_callback):
        raise RuntimeError("bad sdp")

    monkeypatch.setattr(env.handler, "handle_web_request", failing)
    with pytest.raises(RuntimeError):
        post_offer()
    assert env.slots.active == 0
