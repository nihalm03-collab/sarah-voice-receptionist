import re

from loguru import logger
from pipecat.frames.frames import LLMUpdateSettingsFrame, TranscriptionFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.sarvam.llm import SarvamLLMService

from app.agent.prompts import build_system_prompt

_MALAYALAM = re.compile(r"[\u0D00-\u0D7F]")

_HINTS = {
    "en": (
        "CURRENT CALLER LANGUAGE: The caller's latest message was in "
        "English. Reply in English, unless the caller explicitly asks "
        "for another language."
    ),
    "ml": (
        "CURRENT CALLER LANGUAGE: The caller's latest message was in "
        "Malayalam or Manglish. Reply in Malayalam script, unless the "
        "caller explicitly asks for English."
    ),
}


class LanguageHintProcessor(FrameProcessor):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._current = None
        # Built once per call, so the date and calendar are fresh.
        self._base_prompt = build_system_prompt()

    def _detect(self, frame):
        text = frame.text or ""
        if _MALAYALAM.search(text):
            return "ml"
        stt_lang = str(getattr(frame.language, "value", frame.language) or "").lower()
        if stt_lang.startswith("ml"):
            return "ml"
        if len(text.split()) < 2:
            return None  # too short to judge, keep the current language
        if stt_lang.startswith("en"):
            return "en"
        return "en" if re.search(r"[A-Za-z]", text) else None

    async def process_frame(self, frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, TranscriptionFrame):
            lang = self._detect(frame)
            # Never log the text itself: it holds names, phone numbers and symptoms.
            logger.info(
                "Caller language: {} | stt={} | words={}",
                lang, frame.language, len((frame.text or "").split()),
            )
            if lang and lang != self._current:
                self._current = lang
                await self.push_frame(
                    LLMUpdateSettingsFrame(
                        delta=SarvamLLMService.Settings(
                            system_instruction=self._base_prompt + "\n\n" + _HINTS[lang]
                        )
                    )
                )

        await self.push_frame(frame, direction)