"""Saves a call's turns without blocking the audio event loop.

Pipeline event handlers only queue a turn (instant). One background task writes
the turns in the order they were queued, each in a worker thread, so a slow or
locked SQLite commit never stalls audio for this or any other call.
"""
import asyncio
import logging

from app.agent.conversation import conversation_manager

logger = logging.getLogger(__name__)

_STOP = object()


class TranscriptWriter:
    def __init__(self, session_id: str, save=None):
        self.session_id = session_id
        self._save = save or conversation_manager.add_message
        self._queue: asyncio.Queue = asyncio.Queue()
        self._closed = False
        self._task = asyncio.create_task(self._run())  # needs a running loop

    def add(self, role: str, content: str) -> None:
        """Queue one turn. Never blocks."""
        if self._closed:
            logger.warning("Turn arrived after the call ended; not saved")
            return
        self._queue.put_nowait((role, content))

    async def _run(self) -> None:
        while True:
            item = await self._queue.get()
            if item is _STOP:
                return
            role, content = item
            try:
                await asyncio.to_thread(
                    self._save,
                    session_id=self.session_id,
                    role=role,
                    content=content,
                )
            except Exception:
                logger.exception("Could not save a %s turn for session %s", role, self.session_id)

    async def close(self, timeout: float = 10.0) -> None:
        """Wait until every queued turn is saved (at most `timeout` seconds)."""
        if self._closed:
            return
        self._closed = True
        self._queue.put_nowait(_STOP)
        try:
            await asyncio.wait_for(asyncio.shield(self._task), timeout)
        except asyncio.TimeoutError:
            logger.error(
                "Saving the transcript took over %.0fs; %d turn(s) may be missing for session %s",
                timeout, self._queue.qsize(), self.session_id,
            )
            self._task.cancel()
