from fastapi import APIRouter, HTTPException
from app.schemas.chat import ChatRequest, ChatResponse
from app.agent.chat import chat_with_sarah
from app.agent.conversation import conversation_manager

router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)


@router.post("/", response_model=ChatResponse)
async def chat(request: ChatRequest):

    try:
        response = await chat_with_sarah(
            request.session_id,
            request.message
        )

        return ChatResponse(
            session_id=request.session_id,
            response=response
        )

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Sarah is temporarily unable to respond. Please try again."
        )



# Accepts a session ID in the URL. Retrieves that session's messages from SQLite.Returns the conversation as JSON.

@router.get("/{session_id}/history")
async def get_chat_history(session_id: str):
    history = conversation_manager.get_history(session_id)

    return {
        "session_id": session_id,
        "messages": history
    }


# Deletes the conversation and its associated messages..Returns 404 if the session doesn't exist..Returns 200 when deletion succeeds.


@router.delete("/{session_id}")
async def delete_chat_conversation(session_id: str):

    deleted = conversation_manager.delete_conversation(session_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return {
        "session_id": session_id,
        "message": "Conversation deleted successfully"
    }