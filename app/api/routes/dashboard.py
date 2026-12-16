
from fastapi import APIRouter

from app.database.connection import SessionLocal
from app.models.conversation import Conversation
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from app.database.connection import SessionLocal
from app.models.conversation import Conversation

from sqlalchemy import func

router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"]
)

@router.get("/summary")
async def get_dashboard_summary(
    days: int = Query(14, ge=1, le=90)
):
    clinic_tz = ZoneInfo("Asia/Kolkata")

    now = datetime.now(timezone.utc)
    today_local = now.astimezone(clinic_tz).date()

    today_start = datetime.combine(
        today_local,
        datetime.min.time(),
        tzinfo=clinic_tz
    ).astimezone(timezone.utc).replace(tzinfo=None)

    with SessionLocal() as db:
        total_calls = db.query(Conversation).count()

        today_calls = db.query(Conversation).filter(
            Conversation.created_at >= today_start
        ).count()
        new_appointment = db.query(Conversation).filter(
            Conversation.call_reason == "NEW_APPOINTMENT"
        ).count()

        existing_appointment = db.query(Conversation).filter(
            Conversation.call_reason == "EXISTING_APPOINTMENT"
        ).count()

        urgent = db.query(Conversation).filter(
            Conversation.call_reason.in_([
                "TOOTH_PAIN_URGENT",
                "EMERGENCY"
            ])
        ).count()
        reason_rows = (
            db.query(
                Conversation.call_reason,
                func.count(Conversation.id)
            )
            .group_by(Conversation.call_reason)
            .all()
        )

        reason_distribution = [
            {
                "reason": reason,
                "count": count
            }
            for reason, count in reason_rows
            if reason is not None
        ]
        activity_start_date = today_local - timedelta(days=days - 1)

        activity_start = datetime.combine(
            activity_start_date,
            datetime.min.time(),
            tzinfo=clinic_tz
        ).astimezone(timezone.utc).replace(tzinfo=None)

        tomorrow_start = datetime.combine(
            today_local + timedelta(days=1),
            datetime.min.time(),
            tzinfo=clinic_tz
        ).astimezone(timezone.utc).replace(tzinfo=None)

        activity_counts = {
            (activity_start_date + timedelta(days=i)).isoformat(): 0
            for i in range(days)
        }

        activity_calls = db.query(Conversation.created_at).filter(
            Conversation.created_at >= activity_start,
            Conversation.created_at < tomorrow_start
        ).all()

        for (created_at,) in activity_calls:
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)

            local_date = created_at.astimezone(clinic_tz).date().isoformat()
            activity_counts[local_date] += 1

        activity = [
            {"date": day, "count": count}
            for day, count in activity_counts.items()
        ]

        recent_conversations = (
            db.query(Conversation)
            .order_by(Conversation.created_at.desc())
            .limit(6)
            .all()
        )

        recent_calls = []

        for conversation in recent_conversations:
            created_at = conversation.created_at

            if created_at.tzinfo is None:
                created_at = created_at.replace(
                    tzinfo=timezone.utc
                )

            recent_calls.append({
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
            "totals": {
                "total_calls": total_calls,
                "today_calls": today_calls,
                "new_appointment": new_appointment,
                "existing_appointment": existing_appointment,
                "urgent": urgent
            },
            "reason_distribution": reason_distribution,
            "activity": activity,
            "recent_calls": recent_calls
        }