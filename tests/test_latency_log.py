"""Latency log: per-turn and per-call timing lines, numbers only.

No audio, no network: breakdowns are built by hand or produced by feeding
frames to Pipecat's real UserBotLatencyObserver with a fake clock.
"""
import asyncio
import inspect
import logging
from types import SimpleNamespace

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    ClientConnectedFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import FramePushed
from pipecat.observers.user_bot_latency_observer import (
    FunctionCallMetrics,
    LatencyBreakdown,
    LatencyContribution,
    LatencyOwnerKind,
    MeasuredFrom,
    UserBotLatencyObserver,
)
from pipecat.processors.frame_processor import FrameDirection

from app.voice.latency import CallLatencyLog, _p90

LOGGER = "app.voice.latency"


def part(key, secs, owner="SarvamSTTService#0"):
    return LatencyContribution(
        key=key, label=key, owner=owner, owner_kind=LatencyOwnerKind.SERVICE,
        start_time=0.0, duration_secs=secs,
    )


def turn_breakdown(*parts, calls=()):
    return LatencyBreakdown(
        contributions=list(parts),
        measured_from=MeasuredFrom.USER_SILENCE,
        total_secs=sum(p.duration_secs for p in parts),
        function_calls=list(calls),
    )


def test_turn_line_has_total_and_stages(caplog):
    log = CallLatencyLog("pc-1")
    breakdown = turn_breakdown(
        part("endpointing_wait", 0.2), part("transcription", 0.15),
        part("llm_inference", 0.6), part("speech_synthesis", 0.3), part("speech_synthesis", 0.05),
        calls=[FunctionCallMetrics(function_name="book_appointment", start_time=0.0, duration_secs=0.3)],
    )
    with caplog.at_level(logging.INFO, logger=LOGGER):
        asyncio.run(log.on_breakdown(None, breakdown))

    [line] = [r.getMessage() for r in caplog.records]
    assert line.startswith("Latency turn 1: 1.30s")
    assert "vad_wait 0.20" in line and "stt 0.15" in line and "llm 0.60" in line
    assert "tts 0.35" in line  # two synthesis parts are added up
    assert "fn book_appointment 0.30" in line
    assert log.turns == [1.3]


def test_greeting_breakdown_is_not_counted_as_a_turn(caplog):
    log = CallLatencyLog("pc-1")
    greeting = LatencyBreakdown(
        contributions=[part("speech_synthesis", 0.9)],
        measured_from=MeasuredFrom.CLIENT_CONNECTED, total_secs=0.9,
    )
    with caplog.at_level(logging.INFO, logger=LOGGER):
        asyncio.run(log.on_greeting(None, 1.25))
        asyncio.run(log.on_breakdown(None, greeting))
    assert log.turns == []
    assert [r.getMessage() for r in caplog.records] == ["Latency greeting (connect -> first speech): 1.25s"]


def test_turn_without_parts_uses_measured_total(caplog):
    log = CallLatencyLog("pc-1")
    with caplog.at_level(logging.INFO, logger=LOGGER):
        asyncio.run(log.on_measured(None, 2.0))
        asyncio.run(log.on_breakdown(None, LatencyBreakdown()))
        asyncio.run(log.on_breakdown(None, LatencyBreakdown()))  # nothing measured: skipped
    assert log.turns == [2.0]


def test_summary_math():
    log = CallLatencyLog("pc-9")
    log.turns = [1.0, 3.0, 2.0, 1.5, 4.0, 1.2, 1.1, 1.3, 1.4, 6.0]
    log.greeting = 0.8
    assert log.summary() == (
        "Latency summary pc_id=pc-9 turns=10 median=1.45s p90=4.00s max=6.00s greeting=0.80s"
    )
    assert _p90([2.0]) == 2.0


def test_summary_with_no_turns_does_not_crash(caplog):
    log = CallLatencyLog("pc-0")
    with caplog.at_level(logging.INFO, logger=LOGGER):
        log.log_summary()
    assert caplog.records[0].getMessage() == "Latency summary pc_id=pc-0 turns=0 greeting=n/a"


def test_handlers_are_bound_coroutines():
    log = CallLatencyLog("pc-1")
    for handler in (log.on_greeting, log.on_measured, log.on_breakdown):
        assert inspect.iscoroutinefunction(handler)  # Pipecat only awaits these
    assert isinstance(log.observer, UserBotLatencyObserver)


def test_real_observer_times_greeting_and_turn(caplog):
    """Frames through Pipecat's real observer reach our log, with a fake clock."""
    clock = SimpleNamespace(now=100.0)
    log = CallLatencyLog("pc-1", time_source=lambda: clock.now)
    source = SimpleNamespace(name="transport#0")

    async def push(frame):
        await log.observer.on_push_frame(FramePushed(
            source=source, destination=source, frame=frame,
            direction=FrameDirection.DOWNSTREAM, timestamp=0,
        ))

    async def scenario():
        await push(ClientConnectedFrame())
        clock.now = 101.5
        await push(BotStartedSpeakingFrame())            # greeting after 1.5 s
        await push(VADUserStartedSpeakingFrame())
        await push(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=110.2))
        clock.now = 112.0
        await push(BotStartedSpeakingFrame())            # answer 2.0 s after silence
        for _ in range(50):                              # handlers run as tasks
            if log.turns:
                break
            await asyncio.sleep(0.01)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        asyncio.run(scenario())

    assert log.greeting == 1.5
    assert len(log.turns) == 1 and abs(log.turns[0] - 2.0) < 0.01
    assert "turns=1 median=2.00s" in log.summary()


def test_worker_keeps_the_observer():
    from pipecat.pipeline.pipeline import Pipeline
    from app.voice.pipeline import create_pipeline_worker

    log = CallLatencyLog("pc-1")

    async def build():
        return create_pipeline_worker(Pipeline([]), observers=[log.observer])

    worker = asyncio.run(build())
    assert log.observer in worker._observer._observers
