import asyncio
import logging
from app.services.call_classifier import classify_call
from pipecat.frames.frames import TTSSpeakFrame
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from app.agent.conversation import conversation_manager
from pipecat.processors.aggregators.llm_response_universal import (
    UserTurnMessageAddedMessage,
    AssistantTurnStoppedMessage,
)

from app.voice.limits import CallGuard, call_slots
from app.voice.pipeline import (
    create_sarvam_stt_llm,
    create_tts_service,
    create_conversation_context,
    create_webrtc_transport,
    create_voice_pipeline,
    create_pipeline_worker,
    create_worker_runner,
    register_worker,
)

logger = logging.getLogger(__name__)


GREETING_TEXT = "നമസ്കാരം! സ്മൈൽകെയർ ഡെന്റൽ ക്ലിനിക്കിലേക്ക് സ്വാഗതം. ഇന്ന് നിങ്ങളെ എങ്ങനെ സഹായിക്കാനാകും?"


async def run_bot(connection: SmallWebRTCConnection):
    """Runs one call. The call slot taken by /api/offer is always freed."""
    try:
        await _run_call(connection)
    finally:
        call_slots.release()


async def _run_call(connection: SmallWebRTCConnection):
    pc_id = connection.pc_id
    logger.info("Starting bot for pc_id=%s", pc_id)

    session_id = str(pc_id)

    conversation_id = conversation_manager.create_conversation(
        session_id
    )

    logger.info(
        "Conversation created: conversation_id=%s, session_id=%s",
        conversation_id,
        session_id,
    )

    guard = None
    guard_task = None

    try:
        # Initialize speech recognition and language model
        stt, llm = create_sarvam_stt_llm()

        # Initialize the selected TTS provider
        tts = create_tts_service()

        # Create conversation context
        context, user_aggregator, assistant_aggregator = (
            create_conversation_context()
        )
        @user_aggregator.event_handler("on_user_turn_message_added")
        async def on_user_message(aggregator, message: UserTurnMessageAddedMessage):
            if guard:
                guard.touch()

            user_message = message.content.strip()

            if not user_message:
                return

            conversation_manager.add_message(
                session_id=session_id,
                role="user",
                content=user_message
            )

            logger.info("User message saved")


        @assistant_aggregator.event_handler("on_assistant_turn_stopped")
        async def on_assistant_message(aggregator, message: AssistantTurnStoppedMessage):
            if guard:
                guard.touch()

            assistant_message = message.content.strip()

            if not assistant_message:
                return

            conversation_manager.add_message(
                session_id=session_id,
                role="assistant",
                content=assistant_message
            )

            logger.info(
                "Assistant message saved (interrupted=%s)",
                message.interrupted
            )

        # Create WebRTC transport
        transport = create_webrtc_transport(connection)

        # Build the voice pipeline
        pipeline = create_voice_pipeline(
            transport,
            stt,
            llm,
            tts,
            user_aggregator,
            assistant_aggregator,
        )

        # Create worker and runner
        worker = create_pipeline_worker(pipeline)
        runner = create_worker_runner()

        # Ends calls that run too long or go silent.
        guard = CallGuard(worker)

        @transport.event_handler("on_client_connected")
        async def on_client_connected(transport, client):
            logger.info("Client connected: pc_id=%s", pc_id)
            guard.touch()

            # Speak the initial greeting directly
            await worker.queue_frames([
                TTSSpeakFrame(GREETING_TEXT)
            ])

        @transport.event_handler("on_client_disconnected")
        async def on_client_disconnected(transport, client):
            logger.info("Client disconnected: pc_id=%s", pc_id)
            await worker.cancel()

        # Register and start the worker
        await register_worker(runner, worker)
        guard_task = asyncio.create_task(guard.run())
        await runner.run()

    except Exception:
        logger.exception("Bot crashed for pc_id=%s", pc_id)

   
    finally:
        logger.info("Bot finished for pc_id=%s", pc_id)

        if guard_task:
            guard_task.cancel()

        try:
            transcript = conversation_manager.get_history(session_id)

            # Classify only if the caller actually said something.
            user_messages = [
                message for message in transcript
                if message["role"] == "user"
            ]

            if user_messages:
                call_reason = await classify_call(transcript)

                conversation_manager.update_call_reason(
                    session_id=session_id,
                    call_reason=call_reason
                )

                logger.info(
                    "Call reason saved: session_id=%s, reason=%s",
                    session_id,
                    call_reason
                )
            else:
                logger.info(
                    "No user messages found; skipping classification"
                )

        except Exception:
            logger.exception(
                "Failed to classify or save call reason for pc_id=%s",
                pc_id
            )