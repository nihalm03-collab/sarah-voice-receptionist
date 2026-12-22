"""Logs how long Sarah takes to answer, per turn and per call.

Uses Pipecat's UserBotLatencyObserver, which only watches frames, so measuring
adds no delay to the call. A turn is timed from the moment the caller stopped
talking to the moment Sarah's first audio starts.

Only numbers and stage names are logged, never what anyone said.
"""
import logging
import math
import statistics

from pipecat.observers.user_bot_latency_observer import (
    LatencyBreakdown,
    MeasuredFrom,
    UserBotLatencyObserver,
)

logger = logging.getLogger(__name__)

# Pipecat's contribution keys -> short names for the log line.
_SHORT_NAMES = {
    "endpointing_wait": "vad_wait",
    "transcription": "stt",
    "turn_detection": "turn_detect",
    "llm_inference": "llm",
    "llm_tool_call": "llm_tool_call",
    "function_handler": "tool",
    "sentence_aggregation": "sentence_wait",
    "speech_synthesis": "tts",
    "output_transport": "send_audio",
}


def _p90(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.9 * len(ordered)) - 1)]


class CallLatencyLog:
    """One per call. Pass `observer` to the PipelineWorker."""

    def __init__(self, pc_id: str, time_source=None):
        """time_source is for tests only (a fake clock)."""
        self.pc_id = pc_id
        self.turns: list[float] = []
        self.greeting: float | None = None
        self._last_measured: float | None = None

        kwargs = {"time_source": time_source} if time_source else {}
        self.observer = UserBotLatencyObserver(**kwargs)
        # Bound async methods: Pipecat awaits a handler only if
        # inspect.iscoroutinefunction(handler) is true.
        self.observer.add_event_handler("on_first_bot_speech_latency", self.on_greeting)
        self.observer.add_event_handler("on_latency_measured", self.on_measured)
        self.observer.add_event_handler("on_latency_breakdown", self.on_breakdown)

    async def on_greeting(self, observer, seconds: float) -> None:
        self.greeting = seconds
        logger.info("Latency greeting (connect -> first speech): %.2fs", seconds)

    async def on_measured(self, observer, seconds: float) -> None:
        # Fallback total for a turn whose breakdown has no parts.
        self._last_measured = seconds

    async def on_breakdown(self, observer, breakdown: LatencyBreakdown) -> None:
        measured, self._last_measured = self._last_measured, None
        if breakdown.measured_from is MeasuredFrom.CLIENT_CONNECTED:
            return  # the greeting, logged by on_greeting

        if breakdown.contributions:
            total = breakdown.total_secs
        elif measured is not None:
            total = measured
        else:
            return  # nothing was timed (no user turn before this speech)

        self.turns.append(total)
        logger.info("Latency turn %d: %.2fs%s", len(self.turns), total, self._parts(breakdown))

    @staticmethod
    def _parts(breakdown: LatencyBreakdown) -> str:
        parts: dict[str, float] = {}
        for c in breakdown.contributions:
            name = _SHORT_NAMES.get(c.key, c.key)
            parts[name] = parts.get(name, 0.0) + c.duration_secs
        text = "".join(f" | {name} {secs:.2f}" for name, secs in parts.items())
        for call in breakdown.function_calls:
            text += f" | fn {call.function_name} {call.duration_secs:.2f}"
        return text

    def summary(self) -> str:
        greeting = f"{self.greeting:.2f}s" if self.greeting is not None else "n/a"
        if not self.turns:
            return f"Latency summary pc_id={self.pc_id} turns=0 greeting={greeting}"
        return (
            f"Latency summary pc_id={self.pc_id} turns={len(self.turns)} "
            f"median={statistics.median(self.turns):.2f}s p90={_p90(self.turns):.2f}s "
            f"max={max(self.turns):.2f}s greeting={greeting}"
        )

    def log_summary(self) -> None:
        logger.info(self.summary())
