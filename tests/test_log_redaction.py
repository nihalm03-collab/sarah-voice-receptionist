"""Caller speech must not reach the logs (names, phone numbers, symptoms).

No network: LanguageHintProcessor runs in Pipecat's own test pipeline.
"""
import asyncio
import logging
from types import SimpleNamespace

import pytest
from loguru import logger as loguru_logger
from pipecat.frames.frames import ErrorFrame, LLMUpdateSettingsFrame, TranscriptionFrame
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.tests.utils import run_test
from sarvamai.core.api_error import ApiError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.agent.conversation as conversation
import app.agent.tools as tools
from app.core.logging_config import configure_logging
from app.database.connection import Base, engine as app_engine
from app.services import sarvam_service
from app.voice.language_hint import LanguageHintProcessor
from app.voice.transcript import TranscriptWriter
from tests.test_request_conversation_link import FakeParams, booking_args

SECRET = "my number is 9876500009 and my name is Secretname"


@pytest.fixture
def loguru_lines():
    lines = []
    sink_id = loguru_logger.add(lambda m: lines.append(str(m)), level="DEBUG")
    yield lines
    loguru_logger.remove(sink_id)


def frame(text, language=None):
    return TranscriptionFrame(text=text, user_id="caller", timestamp="t", language=language)


def test_language_processor_does_not_log_caller_text(loguru_lines):
    asyncio.run(run_test(
        LanguageHintProcessor(),
        frames_to_send=[frame(SECRET, "en-IN")],
        expected_down_frames=[LLMUpdateSettingsFrame, TranscriptionFrame],
    ))
    joined = "\n".join(loguru_lines)
    assert "Caller language: en" in joined  # the useful part is still logged
    assert "9876500009" not in joined
    assert "Secretname" not in joined


def test_language_processor_still_switches_language(loguru_lines):
    down, _ = asyncio.run(run_test(
        LanguageHintProcessor(),
        frames_to_send=[frame("hello I need an appointment", "en-IN"), frame("എനിക്ക് നാളെ വരണം", "ml-IN")],
        expected_down_frames=[LLMUpdateSettingsFrame, TranscriptionFrame, LLMUpdateSettingsFrame, TranscriptionFrame],
    ))
    instructions = [f.delta.system_instruction for f in down if isinstance(f, LLMUpdateSettingsFrame)]
    assert "in English" in instructions[0]
    assert "Malayalam or Manglish" in instructions[1]


def test_configure_logging_defaults_to_info(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    lines = []
    configure_logging(sink=lambda m: lines.append(str(m)))
    loguru_logger.debug("Transcription: [" + SECRET + "]")  # what Pipecat's STT logs at DEBUG
    loguru_logger.info("kept")
    assert not any("9876500009" in line for line in lines)
    assert any("kept" in line for line in lines)
    assert logging.getLogger().level == logging.INFO


def test_configure_logging_respects_log_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "debug")
    lines = []
    configure_logging(sink=lambda m: lines.append(str(m)))
    loguru_logger.debug("debug line")
    assert any("debug line" in line for line in lines)


def test_bad_log_level_falls_back_to_info(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    lines = []
    configure_logging(sink=lambda m: lines.append(str(m)))
    loguru_logger.debug("hidden")
    loguru_logger.info("shown")
    assert lines and all("hidden" not in line for line in lines)


# --- Forced failures: error logs must not quote the caller either ---------------

NAME, PHONE, SPEECH = "Secretname", "9876500009", "my tooth hurts badly"


@pytest.fixture
def all_logs(caplog, monkeypatch):
    """Everything both loggers write, tracebacks included, as the app configures them."""
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    lines = []
    configure_logging(sink=lambda m: lines.append(str(m)))
    caplog.set_level(logging.INFO)
    return lambda: caplog.text + "\n".join(lines)


@pytest.fixture
def breakable_db(monkeypatch):
    """Temp DB with the app engine's hide_parameters setting. Returns drop(table)."""
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        hide_parameters=app_engine.hide_parameters,
    )
    Base.metadata.create_all(bind=eng)
    factory = sessionmaker(bind=eng, autoflush=False)
    monkeypatch.setattr(conversation, "SessionLocal", factory)
    monkeypatch.setattr(tools, "SessionLocal", factory)
    yield lambda table: Base.metadata.tables[table].drop(eng)
    eng.dispose()


def assert_nothing_private(text):
    for secret in (NAME, PHONE, SPEECH):
        assert secret not in text


def test_failed_transcript_save_does_not_log_the_turn(breakable_db, all_logs):
    conversation.conversation_manager.create_conversation("pc-1")
    breakable_db("messages")

    async def scenario():
        writer = TranscriptWriter("pc-1")  # the real save function
        writer.add("user", f"I am {NAME}, {PHONE}, {SPEECH}")
        await writer.close()

    asyncio.run(scenario())
    text = all_logs()
    assert "Could not save a user turn for session pc-1" in text
    assert "INSERT INTO messages" in text  # it failed while writing this very turn
    assert_nothing_private(text)


@pytest.mark.parametrize("table", ["patients", "appointment_requests"])
def test_failed_booking_does_not_log_the_patient(breakable_db, all_logs, table):
    breakable_db(table)
    params = FakeParams({**booking_args(), "name": NAME, "phone": PHONE})
    asyncio.run(tools.handle_create_appointment(params))

    assert params.results[-1]["success"] is False
    text = all_logs()
    assert "Failed to create appointment request" in text
    assert "OperationalError" in text
    assert_nothing_private(text)


@pytest.mark.parametrize("handler", [tools.handle_create_appointment, tools.handle_check_details])
def test_rejected_details_are_not_logged(all_logs, handler):
    params = FakeParams({**booking_args(), "name": NAME, "phone": PHONE + "77", "service": SPEECH})
    asyncio.run(handler(params))
    text = all_logs()
    assert "rejected" in text
    assert_nothing_private(text)


@pytest.mark.parametrize("call", [
    lambda: sarvam_service.generate_response([{"role": "user", "content": SPEECH}]),
    lambda: sarvam_service.generate_classification(SPEECH),
])
def test_provider_error_reply_is_not_logged(all_logs, monkeypatch, call):
    async def fail(**_kwargs):
        raise ApiError(status_code=400, body=f"bad input: {NAME} {PHONE} {SPEECH}")

    fake = SimpleNamespace(chat=SimpleNamespace(completions=fail))
    monkeypatch.setattr(sarvam_service, "client", fake)
    try:
        asyncio.run(call())
        pytest.fail("the provider error must still reach the caller of this function")
    except RuntimeError:
        logging.getLogger("app.voice.bot").exception("Failed to classify")  # as bot.py does
    text = all_logs()
    assert "ApiError (status 400)" in text  # still enough to find the cause
    assert_nothing_private(text)


def test_loguru_tracebacks_do_not_print_variables(all_logs):
    def fail(spoken):
        raise ValueError("boom" if spoken else "")

    try:
        fail(f"{NAME} {PHONE} {SPEECH}")
    except ValueError:
        loguru_logger.exception("app error")
    text = all_logs()
    assert "app error" in text and "boom" in text
    assert_nothing_private(text)


class FailingProcessor(FrameProcessor):
    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame):
            await self.push_error(f"provider said: {frame.text}")
        else:
            await self.push_frame(frame, direction)


def test_pipecat_error_text_is_hidden(all_logs):
    asyncio.run(run_test(
        FailingProcessor(),
        frames_to_send=[frame(f"{NAME} {PHONE} {SPEECH}")],
        expected_down_frames=[],
        expected_up_frames=[ErrorFrame],
    ))
    text = all_logs()
    assert "FailingProcessor#" in text and "text hidden" in text
    assert_nothing_private(text)


def log_as_pipecat(message, with_exception=False):
    """Log from a module named pipecat.*, the way Pipecat's own files do."""
    code = "try:\n    raise ValueError(m)\nexcept ValueError:\n    " + (
        "logger.exception(m)" if with_exception else "logger.warning(m)"
    )
    exec(code, {"__name__": "pipecat.services.openai.base_llm", "logger": loguru_logger, "m": message})


@pytest.mark.parametrize("with_exception", [False, True])
def test_pipecat_warning_with_tool_arguments_is_hidden(all_logs, with_exception):
    log_as_pipecat(
        f'SarvamLLMService#0: Failed to parse function call arguments: {{"name": "{NAME}", "phone": "{PHONE}"',
        with_exception,
    )
    text = all_logs()
    assert "SarvamLLMService#0" in text and "text hidden" in text
    assert_nothing_private(text)


def test_pipecat_text_is_shown_at_debug(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    lines = []
    configure_logging(sink=lambda m: lines.append(str(m)))
    log_as_pipecat("full details")
    monkeypatch.delenv("LOG_LEVEL")
    configure_logging(sink=lambda m: None)  # back to the safe default
    assert any("full details" in line for line in lines)
