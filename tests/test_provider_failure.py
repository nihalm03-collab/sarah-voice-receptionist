"""When a provider fails, the caller hears an apology instead of silence.

Fake worker and processors; no audio, no network.
"""
import asyncio

from pipecat.frames.frames import EndFrame, ErrorFrame, TTSSpeakFrame
from pipecat.pipeline.worker import ProcessorUnusablePolicy

from app.voice import failover
from app.voice.failover import APOLOGY, RETRY_PROMPT, ProviderFailureHandler


class FakeProcessor:
    def __init__(self, usable=True):
        self.is_usable = usable


class FakeWorker:
    def __init__(self, fail_queue=False):
        self.queued = []
        self.cancelled = False
        self.fail_queue = fail_queue

    async def queue_frames(self, frames):
        if self.fail_queue:
            raise RuntimeError("worker already stopping")
        self.queued.append(list(frames))

    async def cancel(self):
        self.cancelled = True


def error(processor, fatal=False):
    return ErrorFrame(error="provider error", fatal=fatal, processor=processor)


def setup(**worker_kw):
    stt, llm, tts = FakeProcessor(), FakeProcessor(), FakeProcessor()
    worker = FakeWorker(**worker_kw)
    handler = ProviderFailureHandler(worker, stt=stt, llm=llm, tts=tts)
    return handler, worker, stt, llm, tts


def kinds(batch):
    return [type(f) for f in batch]


def test_stt_failure_apologises_then_ends():
    handler, worker, stt, _, _ = setup()
    stt.is_usable = False
    asyncio.run(handler.handle(worker, error(stt)))
    assert len(worker.queued) == 1
    assert kinds(worker.queued[0]) == [TTSSpeakFrame, EndFrame]
    assert worker.queued[0][0].text == APOLOGY


def test_llm_failure_apologises_then_ends():
    handler, worker, _, llm, _ = setup()
    llm.is_usable = False
    asyncio.run(handler.handle(worker, error(llm)))
    assert kinds(worker.queued[0]) == [TTSSpeakFrame, EndFrame]


def test_tts_failure_ends_without_trying_to_speak():
    handler, worker, _, _, tts = setup()
    tts.is_usable = False
    asyncio.run(handler.handle(worker, error(tts)))
    assert kinds(worker.queued[0]) == [EndFrame]


def test_only_the_first_permanent_failure_ends_the_call():
    handler, worker, stt, llm, _ = setup()
    stt.is_usable = llm.is_usable = False
    asyncio.run(handler.handle(worker, error(stt)))
    asyncio.run(handler.handle(worker, error(llm)))
    assert len(worker.queued) == 1


def test_transient_llm_error_asks_the_caller_to_repeat_at_most_every_20s(monkeypatch):
    handler, worker, _, llm, _ = setup()
    clock = [100.0]
    monkeypatch.setattr(failover.time, "monotonic", lambda: clock[0])

    asyncio.run(handler.handle(worker, error(llm)))  # llm still usable: a one-off failure
    assert kinds(worker.queued[0]) == [TTSSpeakFrame]
    assert worker.queued[0][0].text == RETRY_PROMPT

    clock[0] += 5
    asyncio.run(handler.handle(worker, error(llm)))
    assert len(worker.queued) == 1  # too soon, stay quiet

    clock[0] += 20
    asyncio.run(handler.handle(worker, error(llm)))
    assert len(worker.queued) == 2


def test_transient_errors_elsewhere_are_left_to_pipecat():
    handler, worker, stt, _, tts = setup()
    asyncio.run(handler.handle(worker, error(stt)))
    asyncio.run(handler.handle(worker, error(tts)))
    asyncio.run(handler.handle(worker, error(None)))
    assert worker.queued == [] and not worker.cancelled


def test_fatal_errors_are_left_to_pipecat():
    # Pipecat cancels the call itself on a (deprecated) fatal error.
    handler, worker, stt, _, _ = setup()
    stt.is_usable = False
    asyncio.run(handler.handle(worker, error(stt, fatal=True)))
    assert worker.queued == []


def test_unusable_processor_other_than_providers_still_ends_the_call():
    handler, worker, _, _, _ = setup()
    other = FakeProcessor(usable=False)  # e.g. the transport
    asyncio.run(handler.handle(worker, error(other)))
    assert kinds(worker.queued[0]) == [TTSSpeakFrame, EndFrame]


def test_if_ending_gracefully_fails_the_call_is_cancelled():
    handler, worker, stt, _, _ = setup(fail_queue=True)
    stt.is_usable = False
    asyncio.run(handler.handle(worker, error(stt)))
    assert worker.cancelled


def test_worker_policy_lets_the_handler_decide():
    from app.voice.pipeline import create_pipeline_worker
    from pipecat.pipeline.pipeline import Pipeline

    default = create_pipeline_worker(Pipeline([]))
    assert default._processor_unusable_policy == ProcessorUnusablePolicy.END
    handled = create_pipeline_worker(Pipeline([]), unusable_policy=ProcessorUnusablePolicy.CONTINUE)
    assert handled._processor_unusable_policy == ProcessorUnusablePolicy.CONTINUE


def test_handler_runs_through_pipecats_real_event_dispatch():
    """The registered handler is really awaited by a real PipelineWorker."""
    from pipecat.pipeline.pipeline import Pipeline
    from app.voice.pipeline import create_pipeline_worker

    async def scenario():
        real_worker = create_pipeline_worker(Pipeline([]), unusable_policy=ProcessorUnusablePolicy.CONTINUE)
        recorder = FakeWorker()
        stt = FakeProcessor(usable=False)
        handler = ProviderFailureHandler(recorder, stt=stt, llm=FakeProcessor(), tts=FakeProcessor())
        real_worker.add_event_handler("on_pipeline_error", handler.handle)

        await real_worker._call_event_handler("on_pipeline_error", error(stt))
        for _ in range(20):  # handlers run as background tasks
            if recorder.queued:
                break
            await asyncio.sleep(0.01)
        return recorder.queued

    queued = asyncio.run(scenario())
    assert queued and kinds(queued[0]) == [TTSSpeakFrame, EndFrame]
