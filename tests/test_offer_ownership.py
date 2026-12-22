"""A call's WebRTC connection belongs to the user who started it.

Another logged-in user must not renegotiate it (POST /api/offer) or push ICE
candidates into it (PATCH /api/offer). No real WebRTC: the Pipecat handler is faked.
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import app.api.routes.webrtc as webrtc
from tests.test_offer_limits import FakeHandler, env, post_offer  # noqa: F401  (env is a fixture)


class PatchingHandler(FakeHandler):
    def __init__(self):
        super().__init__()
        self.patched = []

    async def handle_patch_request(self, request):
        if request.pc_id not in self._pcs_map:
            raise HTTPException(status_code=404, detail="Peer connection not found")
        self.patched.append(request.pc_id)


@pytest.fixture
def handler(env, monkeypatch):
    h = PatchingHandler()
    monkeypatch.setattr(webrtc, "webrtc_handler", h)
    monkeypatch.setattr(webrtc, "_owners", {})
    return h


def patch_offer(pc_id, user_id):
    request = SimpleNamespace(pc_id=pc_id, candidates=[])
    return asyncio.run(webrtc.ice_candidates(request, SimpleNamespace(id=user_id)))


def test_owner_can_send_ice_candidates(handler):
    call, _ = post_offer(user_id=1)
    assert patch_offer(call["pc_id"], user_id=1) == {"status": "success"}
    assert handler.patched == [call["pc_id"]]


def test_other_user_cannot_send_ice_candidates(handler):
    call, _ = post_offer(user_id=1)
    with pytest.raises(HTTPException) as exc:
        patch_offer(call["pc_id"], user_id=2)
    assert exc.value.status_code == 404
    assert handler.patched == []


def test_unknown_pc_id_patch_is_404(handler):
    with pytest.raises(HTTPException) as exc:
        patch_offer("made-up", user_id=1)
    assert exc.value.status_code == 404


def test_other_user_cannot_renegotiate_a_call(handler, env):
    call, _ = post_offer(user_id=1)
    with pytest.raises(HTTPException) as exc:
        post_offer(pc_id=call["pc_id"], user_id=2)
    assert exc.value.status_code == 404
    assert env.slots.active == 1  # nothing taken or freed


def test_owner_can_renegotiate(handler, env):
    call, _ = post_offer(user_id=1)
    again, _ = post_offer(pc_id=call["pc_id"], user_id=1)
    assert again["pc_id"] == call["pc_id"]
    assert env.slots.active == 1


def test_owner_is_forgotten_when_the_call_closes(handler):
    call, _ = post_offer(user_id=1)
    assert webrtc._owners == {call["pc_id"]: 1}
    asyncio.run(handler._pcs_map[call["pc_id"]].disconnect())
    assert webrtc._owners == {}
    with pytest.raises(HTTPException):
        patch_offer(call["pc_id"], user_id=1)


def test_rejected_call_leaves_no_owner_entry(handler, env, monkeypatch):
    from tests.test_offer_limits import RacingHandler

    racing = RacingHandler()
    monkeypatch.setattr(webrtc, "webrtc_handler", racing)
    first, _ = post_offer(user_id=1)
    post_offer(user_id=1)
    with pytest.raises(HTTPException):
        post_offer(pc_id=first["pc_id"], user_id=1)  # race path, lines full: rejected
    assert set(webrtc._owners) <= set(racing._pcs_map)
