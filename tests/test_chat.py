
import asyncio
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agent.chat import chat_with_sarah
from app.agent.manager import conversation_manager
from app.main import app


client = TestClient(app)


def new_session_id():
    return f"test_{uuid4().hex}"


@pytest.mark.asyncio
async def test_chat_with_sarah():

    session_id = new_session_id()

    with patch(
        "app.agent.chat.generate_response",
        new_callable=AsyncMock
    ) as mock_response:

        mock_response.return_value = "We provide braces at our clinic."

        response = await chat_with_sarah(
            session_id,
            "Do you provide braces?"
        )

    history = conversation_manager.get_history(session_id)

    assert response == "We provide braces at our clinic."
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"
    assert mock_response.call_count == 1


def test_chat_endpoint():

    with patch(
        "app.api.routes.chat.chat_with_sarah",
        new_callable=AsyncMock
    ) as mock_chat:

        mock_chat.return_value = "Yes, we provide braces."

        response = client.post(
            "/chat/",
            json={
                "session_id": new_session_id(),
                "message": "Do you provide braces?"
            }
        )

    assert response.status_code == 200
    assert response.json()["response"] == "Yes, we provide braces."
    mock_chat.assert_called_once()


@pytest.mark.asyncio
async def test_chat_rolls_back_on_ai_failure():

    session_id = new_session_id()

    conversation_manager.create_conversation(session_id)
    conversation_manager.add_message(
        session_id,
        "user",
        "Hello Sarah"
    )

    with patch(
        "app.agent.chat.generate_response",
        new_callable=AsyncMock
    ) as mock_response:

        mock_response.side_effect = RuntimeError(
            "Simulated Sarvam failure"
        )

        with pytest.raises(RuntimeError):
            await chat_with_sarah(
                session_id,
                "Do you provide braces?"
            )

    history = conversation_manager.get_history(session_id)

    assert len(history) == 1
    assert history[0]["content"] == "Hello Sarah"


@pytest.mark.asyncio
async def test_concurrent_messages_are_processed_sequentially():

    session_id = new_session_id()

    first_call_started = asyncio.Event()
    release_first_call = asyncio.Event()
    received_histories = []

    async def fake_generate_response(history):

        received_histories.append(
            [message.copy() for message in history]
        )

        if len(received_histories) == 1:
            first_call_started.set()
            await release_first_call.wait()
            return "First reply"

        return "Second reply"

    with patch(
        "app.agent.chat.generate_response",
        new_callable=AsyncMock,
        side_effect=fake_generate_response
    ) as mock_response:

        first_task = asyncio.create_task(
            chat_with_sarah(session_id, "First message")
        )

        await first_call_started.wait()

        second_task = asyncio.create_task(
            chat_with_sarah(session_id, "Second message")
        )

        await asyncio.sleep(0)

        assert mock_response.call_count == 1

        release_first_call.set()

        first_result, second_result = await asyncio.gather(
            first_task,
            second_task
        )

    history = conversation_manager.get_history(session_id)

    assert first_result == "First reply"
    assert second_result == "Second reply"

    assert received_histories[0] == [
        {"role": "user", "content": "First message"}
    ]

    assert received_histories[1] == [
        {"role": "user", "content": "First message"},
        {"role": "assistant", "content": "First reply"},
        {"role": "user", "content": "Second message"}
    ]

    assert [message["content"] for message in history] == [
        "First message",
        "First reply",
        "Second message",
        "Second reply"
    ]
def test_get_chat_history_endpoint():

    session_id = new_session_id()

    conversation_manager.create_conversation(session_id)

    conversation_manager.add_message(
        session_id, "user", "Do you provide braces?"
    )

    conversation_manager.add_message(
        session_id, "assistant", "Yes, we provide braces."
    )

    response = client.get(
        f"/chat/{session_id}/history"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["session_id"] == session_id
    assert len(data["messages"]) == 2
    assert data["messages"][0]["role"] == "user"
    assert data["messages"][1]["role"] == "assistant"


def test_delete_chat_conversation_endpoint():

    session_id = new_session_id()

    conversation_manager.create_conversation(session_id)

    conversation_manager.add_message(
        session_id, "user", "Hello Sarah"
    )

    response = client.delete(
        f"/chat/{session_id}"
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == session_id

    # Deleting the same conversation again should return 404
    second_response = client.delete(
        f"/chat/{session_id}"
    )

    assert second_response.status_code == 404