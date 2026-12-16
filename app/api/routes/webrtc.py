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


@router.post("/offer")
async def offer(
    request: SmallWebRTCRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
):
    # A request that names an existing connection is a renegotiation, not a new call.
    is_new_call = not getattr(request, "pc_id", None)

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

    async def on_new_connection(connection: SmallWebRTCConnection):
        nonlocal started
        started = True
        call_rate.record(user.id)
        logger.info("New WebRTC connection: pc_id=%s", connection.pc_id)
        # run_bot frees the slot when the call ends.
        background_tasks.add_task(run_bot, connection)

    try:
        result = await webrtc_handler.handle_web_request(
            request=request,
            webrtc_connection_callback=on_new_connection
        )
    except Exception:
        if acquired:
            call_slots.release()
        raise

    if acquired and not started:
        call_slots.release()

    return result


@router.patch("/offer")
async def ice_candidates(request: SmallWebRTCPatchRequest):
    await webrtc_handler.handle_patch_request(request)
    return {"status": "success"}