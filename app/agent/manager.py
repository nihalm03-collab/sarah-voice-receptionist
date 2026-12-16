import asyncio

from app.agent.conversation import conversation_manager

session_locks = {}


def get_session_lock(session_id: str) -> asyncio.Lock:
    if session_id not in session_locks:
        session_locks[session_id] = asyncio.Lock()

    return session_locks[session_id]