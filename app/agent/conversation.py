
from app.database.connection import SessionLocal
from app.models.appointment_request import AppointmentRequest
from app.models.conversation import Conversation
from app.models.message import Message


class ConversationManager:

    def create_conversation(self, session_id: str):

        with SessionLocal() as db:

            conversation = db.query(Conversation).filter(
                Conversation.session_id == session_id
            ).first()

            if conversation:
                return conversation.id

            conversation = Conversation(session_id=session_id)

            db.add(conversation)
            db.commit()
            db.refresh(conversation)

            return conversation.id

    def add_message(self, session_id: str, role: str, content: str):

        with SessionLocal() as db:

            conversation = db.query(Conversation).filter(
                Conversation.session_id == session_id
            ).first()

            if not conversation:
                raise ValueError("Conversation not found")

            message = Message(
                conversation_id=conversation.id,
                role=role,
                content=content
            )

            db.add(message)
            db.commit()
            db.refresh(message)

            return message.id

    def get_history(self, session_id: str):

        with SessionLocal() as db:

            conversation = db.query(Conversation).filter(
                Conversation.session_id == session_id
            ).first()

            if not conversation:
                return []

            messages = db.query(Message).filter(
                Message.conversation_id == conversation.id
            ).order_by(Message.id).all()

            return [
                {
                    "role": message.role,
                    "content": message.content
                }
                for message in messages
            ]

    def delete_message(self, message_id: int):

        with SessionLocal() as db:

            message = db.query(Message).filter(
                Message.id == message_id
            ).first()

            if message:
                db.delete(message)
                db.commit()

    def delete_conversation(self, session_id: str):

        with SessionLocal() as db:

            conversation = db.query(Conversation).filter(
                Conversation.session_id == session_id
            ).first()

            if not conversation:
                return False

            # Keep any appointment requests from this call, just unlink them. Done here
            # because older databases may lack "ON DELETE SET NULL" on this column.
            db.query(AppointmentRequest).filter(
                AppointmentRequest.conversation_id == conversation.id
            ).update({"conversation_id": None}, synchronize_session=False)

            db.delete(conversation)
            db.commit()

        return True
    def update_call_reason(self, session_id: str, call_reason: str):

        with SessionLocal() as db:

            conversation = db.query(Conversation).filter(
                Conversation.session_id == session_id
            ).first()

            if not conversation:
                raise ValueError("Conversation not found")

            conversation.call_reason = call_reason

            db.commit()

            return conversation.call_reason


conversation_manager = ConversationManager()
