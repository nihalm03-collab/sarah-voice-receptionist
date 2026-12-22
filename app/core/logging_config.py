"""One place to set log levels for both stdlib logging and loguru (used by Pipecat).

Default INFO. Pipecat logs caller transcriptions and LLM context at DEBUG, so DEBUG
must stay off in normal use: those lines contain patient names, phone numbers and
symptoms. Set LOG_LEVEL=DEBUG only for local debugging, and never ship those logs.

Pipecat also puts caller data in some warnings and errors (tool arguments it could not
parse, text it could not speak, provider error replies). Unless LOG_LEVEL is DEBUG,
those lines keep where they came from but not their text.
"""
import logging
import os
import re
import sys

from loguru import logger

_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}
_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"


def _level() -> str:
    level = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    return level if level in _LEVELS else "INFO"


# The start of a Pipecat message that is safe to keep, e.g. "SarvamLLMService#0".
_PROCESSOR = re.compile(r"\w+#\d+")


def _hide_pipecat_text(record) -> None:
    """Loguru patcher: runs before every sink, so no sink can see the hidden text."""
    if not (record["name"] or "").startswith("pipecat") or record["level"].no < 30:
        return
    source = _PROCESSOR.match(record["message"])
    error = record["exception"]
    kind = f" {error.type.__name__}" if error and error.type else ""
    record["message"] = (
        f"{source.group(0) if source else 'Pipecat'}: {record['level'].name.lower()}{kind} "
        "(text hidden, it may quote the caller; use LOG_LEVEL=DEBUG locally to see it)"
    )
    record["exception"] = None  # a traceback ends with the error text


def configure_logging(sink=sys.stderr) -> str:
    level = _level()

    # stdlib logging (the app's own modules)
    logging.basicConfig(level=level, format=_FORMAT)
    logging.getLogger().setLevel(level)

    # loguru (Pipecat and language_hint). Its default sink logs DEBUG and up.
    logger.remove()
    # diagnose=False: otherwise tracebacks print the value of every variable.
    logger.add(sink, level=level, diagnose=False)
    logger.configure(patcher=(lambda record: None) if level == "DEBUG" else _hide_pipecat_text)
    return level
