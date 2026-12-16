
from uuid import uuid4

from app.agent.conversation import ConversationManager


def new_session_id():
    return f"test_{uuid4().hex}"


def test_separate_conversations():

    manager = ConversationManager()

    patient_1_id = new_session_id()
    patient_2_id = new_session_id()

    manager.create_conversation(patient_1_id)
    manager.create_conversation(patient_2_id)

    manager.add_message(
        patient_1_id, "user", "Do you provide braces?"
    )

    manager.add_message(
        patient_2_id, "user", "What are your working hours?"
    )

    patient_1 = manager.get_history(patient_1_id)
    patient_2 = manager.get_history(patient_2_id)

    assert len(patient_1) == 1
    assert len(patient_2) == 1

    assert patient_1[0]["content"] == "Do you provide braces?"
    assert patient_2[0]["content"] == "What are your working hours?"


def test_new_conversation_is_empty():

    manager = ConversationManager()
    session_id = new_session_id()

    manager.create_conversation(session_id)

    assert manager.get_history(session_id) == []


def test_messages_are_stored_in_order():

    manager = ConversationManager()
    session_id = new_session_id()

    manager.create_conversation(session_id)

    manager.add_message(session_id, "user", "Hello")
    manager.add_message(session_id, "assistant", "How can I help?")

    history = manager.get_history(session_id)

    assert len(history) == 2
    assert history[0]["content"] == "Hello"
    assert history[1]["content"] == "How can I help?"


def test_unknown_session_returns_empty_history():

    manager = ConversationManager()

    assert manager.get_history(new_session_id()) == []


def test_conversation_persists_across_manager_instances():

    session_id = new_session_id()

    manager_1 = ConversationManager()
    manager_1.create_conversation(session_id)

    manager_1.add_message(session_id, "user", "Hello Sarah")
    manager_1.add_message(session_id, "assistant", "Hello! How can I help?")

    # Simulate accessing the database through a fresh manager
    manager_2 = ConversationManager()

    history = manager_2.get_history(session_id)

    assert len(history) == 2
    assert history[0]["content"] == "Hello Sarah"
    assert history[1]["content"] == "Hello! How can I help?"


def test_delete_conversation_removes_messages():

    manager = ConversationManager()
    session_id = new_session_id()

    manager.create_conversation(session_id)
    manager.add_message(session_id, "user", "Hello Sarah")
    manager.add_message(session_id, "assistant", "Hello!")

    deleted = manager.delete_conversation(session_id)

    assert deleted is True
    assert manager.get_history(session_id) == []


def test_delete_unknown_conversation():

    manager = ConversationManager()

    deleted = manager.delete_conversation(new_session_id())

    assert deleted is False