import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.smallwebrtc.request_handler import (
    SmallWebRTCPatchRequest,
    SmallWebRTCRequest,
    SmallWebRTCRequestHandler,
)

from app.core.security import get_current_user
from app.models.user import User
from app.voice.bot import run_bot
from app.voice.limits import call_rate, call_slots

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api",
    tags=["WebRTC"]
)

webrtc_handler = SmallWebRTCRequestHandler()

# pc_id -> id of the user who started that call. Entries are removed when the
# connection closes, so this only holds live calls. Single worker only (in memory).
_owners: dict[str, int] = {}


def _is_known_connection(pc_id) -> bool:
    """True only if pc_id is an active connection tracked by this server."""
    if not pc_id:
        return False
    return pc_id in getattr(webrtc_handler, "_pcs_map", {})


@router.post("/offer")
async def offer(
    request: SmallWebRTCRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
):
    # Only a pc_id that belongs to a live connection on THIS server is a renegotiation.
    # An unknown or made-up pc_id is a new call, so it must pass the same checks.
    pc_id = getattr(request, "pc_id", None)
    is_new_call = not _is_known_connection(pc_id)

    # Only the user who started a call may renegotiate it. Same 404 as an unknown
    # connection, so other users cannot even tell that it exists.
    if not is_new_call and _owners.get(pc_id) != user.id:
        raise HTTPException(status_code=404, detail="Peer connection not found")

    acquired = False
    if is_new_call:
        call_rate.check(user.id)
        if not call_slots.try_acquire():
            raise HTTPException(
                status_code=503,
                detail="All lines are busy. Please try again in a moment.",
            )
        acquired = True

    started = False
    rejection: HTTPException | None = None
    rejected_connection: SmallWebRTCConnection | None = None

    async def on_new_connection(connection: SmallWebRTCConnection):
        nonlocal started, acquired, rejection, rejected_connection
        # Race: the pc_id was known when we checked, but the connection closed before the
        # handler ran, so Pipecat made a new one. Run the checks now instead of skipping them.
        # Pipecat swallows exceptions raised here and registers the connection after this
        # callback, so remember the rejection and clean up after the handler returns.
        if not acquired:
            try:
                call_rate.check(user.id)
            except HTTPException as exc:
                rejection = exc
            else:
                if call_slots.try_acquire():
                    acquired = True
                else:
                    rejection = HTTPException(
                        status_code=503,
                        detail="All lines are busy. Please try again in a moment.",
                    )
            if rejection:
                rejected_connection = connection
                return
        started = True
        _owners[connection.pc_id] = user.id

        @connection.event_handler("closed")
        async def _forget_owner(closed_connection):
            _owners.pop(closed_connection.pc_id, None)

        call_rate.record(user.id)
        logger.info("New WebRTC connection: pc_id=%s", connection.pc_id)
        # run_bot frees the slot when the call ends, and only because we took one.
        background_tasks.add_task(run_bot, connection, slot_acquired=True)

    try:
        result = await webrtc_handler.handle_web_request(
            request=request,
            webrtc_connection_callback=on_new_connection
        )
    except Exception:
        if acquired and not started:
            call_slots.release()
        raise

    if acquired and not started:
        call_slots.release()

    if rejection:
        if rejected_connection is not None:
            getattr(webrtc_handler, "_pcs_map", {}).pop(rejected_connection.pc_id, None)
            await rejected_connection.disconnect()
        raise rejection

    return result


@router.patch("/offer")
async def ice_candidates(
    request: SmallWebRTCPatchRequest,
    user: User = Depends(get_current_user),
):
    # ICE candidates only for your own live call.
    if _owners.get(request.pc_id) != user.id:
        raise HTTPException(status_code=404, detail="Peer connection not found")
    await webrtc_handler.handle_patch_request(request)
    return {"status": "success"}