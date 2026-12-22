
import os
from dotenv import load_dotenv

from pipecat.pipeline.pipeline import Pipeline
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.transcriptions.language import Language
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.workers.runner import WorkerRunner
from pipecat.turns.user_start import MinWordsUserTurnStartStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.pipeline.worker import (
    PipelineWorker,
    PipelineParams,
    ProcessorUnusablePolicy,
)
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.base_transport import TransportParams
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.services.cartesia.tts import CartesiaTTSService

from app.voice.number_words import english_numbers_to_words
from app.voice.language_hint import LanguageHintProcessor

from app.agent.prompts import build_system_prompt
from app.agent.tools import END_CALL_TOOL, CHECK_DETAILS_TOOL, create_appointment_tool


load_dotenv()


# --------------------------------------------------
# SARVAM: SPEECH RECOGNITION + LANGUAGE MODEL
# --------------------------------------------------

def create_sarvam_stt_llm():
    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is missing")

    stt = SarvamRealtimeSTTService(
        api_key=api_key,
        settings=SarvamRealtimeSTTService.Settings(
            model="saaras:v4",
            language=None,
            stream_type="balanced",
        ),
    )

    llm = SarvamLLMService(
        api_key=api_key,
        settings=SarvamLLMService.Settings(
            model="sarvam-105b-conversations",
             system_instruction=build_system_prompt(),
            temperature=0.6,
            max_tokens=150,
        ),
    )

    return stt, llm


# --------------------------------------------------
# SARVAM: TEXT TO SPEECH
# --------------------------------------------------

def create_sarvam_tts():
    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is missing")

    return SarvamTTSService(
        api_key=api_key,
        settings=SarvamTTSService.Settings(
            model="bulbul:v3",
            voice="priya",
            language=Language.ML_IN,
        ),
        text_transforms=[("*", english_numbers_to_words)],
    )


# Optional factory that creates all three Sarvam services.
def create_sarvam_services():
    stt, llm = create_sarvam_stt_llm()
    tts = create_sarvam_tts()

    return stt, llm, tts


# --------------------------------------------------
# CARTESIA: TEXT TO SPEECH
# --------------------------------------------------

def create_cartesia_tts():
    api_key = os.getenv("CARTESIA_API_KEY")
    voice_id = os.getenv("CARTESIA_VOICE_ID")

    if not api_key:
        raise RuntimeError("CARTESIA_API_KEY is missing")

    if not voice_id:
        raise RuntimeError("CARTESIA_VOICE_ID is missing")

    return CartesiaTTSService(
        api_key=api_key,
        settings=CartesiaTTSService.Settings(
            model="sonic-3.6",
            voice=voice_id,
            language="ml-IN"
        ),
        text_transforms=[("*", english_numbers_to_words)],
    )


# --------------------------------------------------
# TTS PROVIDER SELECTION
# --------------------------------------------------

def create_tts_service():
    provider = os.getenv("TTS_PROVIDER", "sarvam").lower()

    if provider == "sarvam":
        return create_sarvam_tts()

    elif provider == "cartesia":
        return create_cartesia_tts()

    else:
        raise ValueError(
            f"Unsupported TTS provider: {provider}. "
            "Choose 'sarvam' or 'cartesia'."
        )


# --------------------------------------------------
# CONVERSATION CONTEXT
# --------------------------------------------------

def create_conversation_context(conversation_id: int | None = None):
    """conversation_id is this call's Conversation row; booked requests link to it."""
    context = LLMContext(
         tools=[
             create_appointment_tool(conversation_id),
             END_CALL_TOOL,
             CHECK_DETAILS_TOOL,
         ],
    )
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(),
            user_turn_strategies=UserTurnStrategies(
                start=[MinWordsUserTurnStartStrategy(min_words=2)]
            ),
        ),
    )

    return context, user_aggregator, assistant_aggregator


# --------------------------------------------------
# VOICE PIPELINE
# --------------------------------------------------

def create_voice_pipeline(
    transport,
    stt,
    llm,
    tts,
    user_aggregator,
    assistant_aggregator,
):
    pipeline = Pipeline([
        transport.input(),
        stt,
        LanguageHintProcessor(),
        user_aggregator,
        llm,
        tts,
        transport.output(),
        assistant_aggregator,
    ])

    return pipeline


# --------------------------------------------------
# PIPELINE WORKER
# --------------------------------------------------

def create_pipeline_worker(
    pipeline,
    unusable_policy: ProcessorUnusablePolicy = ProcessorUnusablePolicy.END,
    observers=None,
):
    """unusable_policy=CONTINUE only together with a ProviderFailureHandler,
    which then ends the call itself (see app/voice/failover.py).
    observers: frame watchers such as the latency log (app/voice/latency.py)."""
    worker = PipelineWorker(
        pipeline,
        observers=observers,
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=True,
        ),
        processor_unusable_policy=unusable_policy,
    )

    return worker


# --------------------------------------------------
# WORKER RUNNER
# --------------------------------------------------

def create_worker_runner():
    return WorkerRunner(handle_sigint=False)


async def register_worker(runner, worker):
    await runner.add_workers(worker)


# --------------------------------------------------
# WEBRTC TRANSPORT
# --------------------------------------------------

def create_webrtc_transport(webrtc_connection):
    transport = SmallWebRTCTransport(
        webrtc_connection=webrtc_connection,
        params=TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
        ),
    )

    return transport
