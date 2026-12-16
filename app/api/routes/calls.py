
from fastapi import APIRouter, HTTPException

from app.database.connection import SessionLocal
from app.models.conversation import Conversation
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(
    prefix="/api/calls",
    tags=["Calls"]
)


@router.get("")
def get_calls(
    q: str | None = None,
    reason: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100)
):
    with SessionLocal() as db:

        query = db.query(Conversation)

        # Search by session ID
        if q:
            query = query.filter(
                Conversation.session_id.contains(q, autoescape=True)
            )

        # Filter by call reason
        if reason:
            if reason.upper() == "UNCLASSIFIED":
                query = query.filter(
                    Conversation.call_reason.is_(None)
                )
            else:
                query = query.filter(
                    Conversation.call_reason == reason.upper()
                )

        # Convert clinic-local dates to UTC boundaries
        clinic_tz = ZoneInfo("Asia/Kolkata")

        if date_from:
            start = datetime.combine(
                date_from, time.min, tzinfo=clinic_tz
            ).astimezone(timezone.utc).replace(tzinfo=None)

            query = query.filter(
                Conversation.created_at >= start
            )

        if date_to:
            end = datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=clinic_tz
            ).astimezone(timezone.utc).replace(tzinfo=None)

            query = query.filter(
                Conversation.created_at < end
            )

        total = query.count()

        conversations = (
            query.order_by(Conversation.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

        items = []

        for conversation in conversations:
            created_at = conversation.created_at

            # SQLite may return naive UTC timestamps
            if created_at.tzinfo is None:
                created_at = created_at.replace(
                    tzinfo=timezone.utc
                )

            items.append({
                "session_id": conversation.session_id,
                "created_at": created_at.isoformat().replace(
                    "+00:00", "Z"
                ),
                "call_reason": conversation.call_reason,
                "message_count": len(conversation.messages),
                "status": (
                    "classified"
                    if conversation.call_reason
                    else "unclassified"
                )
            })

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size
        }


@router.get("/{session_id}")
def get_call_details(session_id: str):

    with SessionLocal() as db:

        conversation = db.query(Conversation).filter(
            Conversation.session_id == session_id
        ).first()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Call not found"
            )

        created_at = conversation.created_at

        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        return {
            "session_id": conversation.session_id,
            "created_at": created_at.isoformat().replace("+00:00", "Z"),
            "call_reason": conversation.call_reason,
            "status": (
                "classified"
                if conversation.call_reason
                else "unclassified"
            ),
            "messages": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "created_at": message.created_at.isoformat()
                }
                for message in conversation.messages
            ]
        }
