"""What the caller hears when a provider (STT, LLM, TTS) fails.

Pipecat reports errors with an ErrorFrame and marks a processor unusable when the
error is permanent (bad key, provider down). Without this, the caller hears silence
until the 90 s idle timeout. The worker runs with ProcessorUnusablePolicy.CONTINUE,
so this handler decides, and can put the apology ahead of the end of the call.
"""
import logging
import time

from pipecat.frames.frames import EndFrame, TTSSpeakFrame

logger = logging.getLogger(__name__)

# Bilingual, like the call-limit goodbye: the caller may be speaking either language.
APOLOGY = (
    "ക്ഷമിക്കണം, ഇപ്പോൾ ഒരു സാങ്കേതിക പ്രശ്നം ഉണ്ട്. "
    "ദയവായി കുറച്ചു കഴിഞ്ഞ് വീണ്ടും വിളിക്കുക. "
    "Sorry, we are having a technical problem. Please call again in a little while."
)
RETRY_PROMPT = "ക്ഷമിക്കണം, ഒന്നുകൂടി പറയാമോ? Sorry, could you say that again?"
RETRY_GAP_SECONDS = 20


class ProviderFailureHandler:
    """Register handler.handle (not the instance) for "on_pipeline_error".

    Pipecat awaits a handler only if inspect.iscoroutinefunction() is true, which
    holds for a bound async method but not for an object with an async __call__.
    """

    def __init__(self, worker, *, stt, llm, tts):
        self.worker = worker
        self.stt, self.llm, self.tts = stt, llm, tts
        self._ending = False
        self._last_retry = None

    async def handle(self, worker, frame) -> None:
        processor = getattr(frame, "processor", None)

        # A (deprecated) fatal error makes Pipecat cancel the call by itself.
        if getattr(frame, "fatal", False) or self._ending:
            return

        if processor is not None and not processor.is_usable:
            await self._end_call(processor)
        elif processor is self.llm:
            await self._ask_to_repeat()
        # Any other passing error: Pipecat logs it and the call carries on.

    async def _end_call(self, processor) -> None:
        self._ending = True
        # Log the processor type only: error text can quote the caller's request.
        logger.error("%s stopped working; ending the call", type(processor).__name__)
        if processor is self.tts:
            frames = [EndFrame()]  # the voice itself is down, nothing can be spoken
        else:
            frames = [TTSSpeakFrame(APOLOGY), EndFrame()]  # apology plays, then the end
        try:
            await self.worker.queue_frames(frames)
        except Exception:
            logger.exception("Could not end the call gracefully; cancelling it")
            await self.worker.cancel()

    async def _ask_to_repeat(self) -> None:
        now = time.monotonic()
        if self._last_retry is not None and now - self._last_retry < RETRY_GAP_SECONDS:
            return
        self._last_retry = now
        logger.warning("LLM request failed once; asking the caller to repeat")
        try:
            await self.worker.queue_frames([TTSSpeakFrame(RETRY_PROMPT)])
        except Exception:
            logger.exception("Could not queue the repeat prompt")
