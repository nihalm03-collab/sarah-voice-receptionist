"""bot._run_call: every database call happens off the event loop, in order.

Runs the real _run_call with fake services (no WebRTC, no Sarvam, no database):
a fake runner plays turns through the real event handlers, then the call ends,
so the cleanup path (save, read back, classify) runs as after a hang-up.
"""
import asyncio
import threading
from types import SimpleNamespace

import pytest

import app.voice.bot as bot
import app.voice.transcript as transcript


class FakeConversationStore:
    def __init__(self):
        self.calls = []        # (method, thread id)
        self.messages = []

    def _note(self, name):
        self.calls.append((name, threading.get_ident()))

    def create_conversation(self, session_id):
        self._note("create_conversation")
        return 42

    def add_message(self, session_id, role, content):
        self._note("add_message")
        self.messages.append({"role": role, "content": content})

    def get_history(self, session_id):
        self._note("get_history")
        return list(self.messages)

    def update_call_reason(self, session_id, call_reason):
        self._note("update_call_reason")
        self.reason = call_reason


class FakeAggregator:
    def __init__(self):
        self.handlers = {}

    def event_handler(self, name):
        def decorator(fn):
            self.handlers[name] = fn
            return fn
        return decorator


@pytest.fixture
def fake_call(monkeypatch):
    store = FakeConversationStore()
    user_agg, assistant_agg = FakeAggregator(), FakeAggregator()
    contexts = []

    monkeypatch.setattr(bot, "conversation_manager", store)
    monkeypatch.setattr(transcript, "conversation_manager", store)
    monkeypatch.setattr(bot, "create_sarvam_stt_llm", lambda: ("stt", "llm"))
    monkeypatch.setattr(bot, "create_tts_service", lambda: "tts")

    def fake_context(conversation_id):
        contexts.append(conversation_id)
        return "context", user_agg, assistant_agg

    monkeypatch.setattr(bot, "create_conversation_context", fake_context)

    async def classify(history):
        store.classified = history
        return "NEW_APPOINTMENT"

    monkeypatch.setattr(bot, "classify_call", classify)
    return SimpleNamespace(store=store, user=user_agg, assistant=assistant_agg, contexts=contexts)


class FakeTransport(FakeAggregator):
    pass


class FakeWorker:
    def __init__(self):
        self.handlers = {}

    def add_event_handler(self, name, handler):
        self.handlers[name] = handler

    async def cancel(self):
        return None


def run_call_with_turns(monkeypatch, fake_call, turns):
    """Run the real _run_call; a fake runner plays the turns, then the call ends."""

    class FakeRunner:
        async def run(self):
            for role, text in turns:
                agg = fake_call.user if role == "user" else fake_call.assistant
                name = "on_user_turn_message_added" if role == "user" else "on_assistant_turn_stopped"
                await agg.handlers[name](agg, SimpleNamespace(content=text, interrupted=False))
            # the caller hangs up here

    async def no_op(*_args, **_kwargs):
        return None

    monkeypatch.setattr(bot, "create_webrtc_transport", lambda connection: FakeTransport())
    monkeypatch.setattr(bot, "create_voice_pipeline", lambda *args: "pipeline")
    workers = []

    def make_worker(pipeline, unusable_policy=None, observers=None):
        worker = FakeWorker()
        worker.observers = observers
        workers.append((worker, unusable_policy))
        return worker

    monkeypatch.setattr(bot, "create_pipeline_worker", make_worker)
    fake_call.workers = workers
    monkeypatch.setattr(bot, "create_worker_runner", FakeRunner)
    monkeypatch.setattr(bot, "register_worker", no_op)

    async def scenario():
        await bot._run_call(SimpleNamespace(pc_id="pc-test"))
        return threading.get_ident()

    return asyncio.run(scenario())


def test_turns_and_cleanup_run_off_the_event_loop(monkeypatch, fake_call):
    loop_thread = run_call_with_turns(
        monkeypatch, fake_call, [("user", "I need an appointment"), ("assistant", "Sure, your name?")]
    )
    store = fake_call.store
    names = [n for n, _ in store.calls]
    assert names == ["create_conversation", "add_message", "add_message", "get_history", "update_call_reason"]
    assert all(t != loop_thread for _, t in store.calls)  # no DB work on the audio loop
    assert [m["role"] for m in store.messages] == ["user", "assistant"]
    assert store.classified == store.messages  # classified after every turn was saved
    assert store.reason == "NEW_APPOINTMENT"
    assert fake_call.contexts == [42]  # the per-call tool got this call's conversation id

    from pipecat.pipeline.worker import ProcessorUnusablePolicy
    from app.voice.failover import ProviderFailureHandler
    worker, policy = fake_call.workers[0]
    assert policy == ProcessorUnusablePolicy.CONTINUE
    registered = worker.handlers["on_pipeline_error"]
    assert isinstance(registered.__self__, ProviderFailureHandler)
    import inspect
    assert inspect.iscoroutinefunction(registered)  # Pipecat only awaits these

    from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
    assert len(worker.observers) == 1
    assert isinstance(worker.observers[0], UserBotLatencyObserver)  # latency is measured


def test_call_without_user_speech_is_not_classified(monkeypatch, fake_call):
    run_call_with_turns(monkeypatch, fake_call, [("assistant", "Hello?")])
    names = [n for n, _ in fake_call.store.calls]
    assert "update_call_reason" not in names
    assert not hasattr(fake_call.store, "classified")
