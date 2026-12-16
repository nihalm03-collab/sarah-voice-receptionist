
from app.agent.manager import conversation_manager, get_session_lock
from app.services.sarvam_service import generate_response


async def chat_with_sarah(session_id: str, user_message: str):

    lock = get_session_lock(session_id)

    async with lock:

        # Create the conversation if it doesn't exist
        conversation_manager.create_conversation(session_id)

        # Save the patient's message
        user_message_id = conversation_manager.add_message(
            session_id,
            "user",
            user_message
        )

        try:
            # Retrieve complete conversation history
            history = conversation_manager.get_history(session_id)

            # Generate Sarah's response
            response = await generate_response(history)

            # Save Sarah's response
            conversation_manager.add_message(
                session_id,
                "assistant",
                response
            )

            return response

        except Exception:
            # Remove the patient's message if AI generation fails
            conversation_manager.delete_message(user_message_id)
            raise
