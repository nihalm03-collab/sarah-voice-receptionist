import asyncio
import logging
import re
import threading

from pipecat.services.llm_service import FunctionCallParams
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema

from app.agent.validation import (
    AppointmentValidationError,
    validate_appointment,
    validate_partial,
)
from app.database.connection import SessionLocal
from app.services.appointment_service import book_or_reuse_request

from pipecat.frames.frames import (
    EndWorkerFrame,
    FunctionCallResultProperties,
    TTSSpeakFrame,
)

logger = logging.getLogger(__name__)


# One booking at a time in this process, so the duplicate check and the insert
# cannot interleave between two identical saves. A booking takes milliseconds.
_booking_lock = threading.Lock()


def _save_appointment(data: dict, conversation_id: int | None = None) -> dict:
    """Runs in a worker thread so the database never blocks live audio."""
    with _booking_lock:
        db = SessionLocal()
        try:
            appointment, created = book_or_reuse_request(
                db=db, conversation_id=conversation_id, **data
            )
            return {
                "appointment_id": appointment.id,
                "status": appointment.status,
                "created": created,
            }
        finally:
            db.close()


async def handle_create_appointment(
    params: FunctionCallParams, conversation_id: int | None = None
):
    """conversation_id links the saved request to its call (None outside a call)."""
    logger.info("Appointment tool called")

    # The server checks every value. The prompt is only a request.
    try:
        data = validate_appointment(params.arguments or {})
    except AppointmentValidationError as exc:
        logger.info("Appointment details rejected: %s", exc.problems)
        await params.result_callback({
            "success": False,
            "message": exc.message,
        })
        return

    try:
        saved = await asyncio.to_thread(_save_appointment, data, conversation_id)

        result = {
            "success": True,
            "appointment_id": saved["appointment_id"],
            "status": saved["status"],
            "message": "Appointment request saved. Clinic staff will confirm availability.",
        }
        if not saved["created"]:
            # A retry (e.g. after an interruption): same request, nothing new saved.
            result["already_saved"] = True
            result["message"] = (
                "This appointment request was already saved earlier in the call. "
                "Do not save it again. Clinic staff will confirm availability."
            )

    except Exception:
        logger.exception("Failed to create appointment request")

        result = {
            "success": False,
            "message": "Unable to save the appointment request. Please try again later.",
        }

    await params.result_callback(result)


async def handle_check_details(params: FunctionCallParams):
    try:
        cleaned = validate_partial(params.arguments or {})
    except AppointmentValidationError as exc:
        logger.info("Early check rejected: %s", exc.problems)
        await params.result_callback({"valid": False, "message": exc.message})
        return

    logger.info("Early check passed for: %s", sorted(cleaned))

    result = {"valid": True}
    if "phone" in cleaned:
        result["phone_digits"] = cleaned["phone"]
    await params.result_callback(result)

def create_appointment_tool(conversation_id: int | None = None) -> FunctionSchema:
    """Build the booking tool for ONE call, bound to that call's conversation.

    Each call gets its own tool, so no global state is needed to know which
    call a request came from.
    """

    async def handler(params: FunctionCallParams):
        await handle_create_appointment(params, conversation_id=conversation_id)

    return FunctionSchema(**_CREATE_APPOINTMENT_SPEC, handler=handler)


_CREATE_APPOINTMENT_SPEC = dict(
    name="create_appointment_request",
    description=(
        "Save a patient's appointment request at SmileCare Dental Clinic. "
        "Use this only after collecting the patient's name, 10-digit phone "
        "number, dental service, preferred date, and preferred time. "
        "This creates a pending request, not a confirmed appointment."
    ),
    properties={
        "name": {
            "type": "string",
            "description": "Patient's full name",
        },
        "phone": {
            "type": "string",
            "description": "Patient's 10-digit Indian mobile number",
        },
        "service": {
            "type": "string",
            "description": "Dental service requested",
        },
        "preferred_date": {
            "type": "string",
            "description": "Preferred date in YYYY-MM-DD format",
        },
        "preferred_time": {
            "type": "string",
            "description": "Preferred time in HH:MM format",
        },
        "doctor": {
            "type": "string",
            "description": (
                "The doctor for this appointment, exactly as listed in the "
                "verified information, in English, for example "
                "Doctor Anitha Menon"
            ),
        },
    },
    required=[
        "name",
        "phone",
        "service",
        "preferred_date",
        "preferred_time",
    ],
)

CHECK_DETAILS_TOOL = FunctionSchema(
    name="check_appointment_details",
    description=(
        "Check appointment details against the clinic's rules. This saves "
        "nothing. Call it right after the caller gives a phone number, and "
        "right after both the preferred date and time are known. Pass only "
        "the fields you want to check. Never use it to save a request."
    ),
    properties={
        "phone": {
            "type": "string",
            "description": (
                "Phone number exactly as the caller said it, including "
                "words such as double or triple"
            ),
        },
        "preferred_date": {
            "type": "string",
            "description": "Preferred date in YYYY-MM-DD format",
        },
        "preferred_time": {
            "type": "string",
            "description": "Preferred time in HH:MM 24-hour format",
        },
        "doctor": {
            "type": "string",
            "description": (
                "The doctor for this appointment, exactly as listed in the "
                "verified information, in English, for example "
                "Doctor Anitha Menon"
            ),
        },
    },
    required=[],
    handler=handle_check_details,
)

_MALAYALAM = re.compile(r"[\u0D00-\u0D7F]")

GOODBYE_EN = "Thank you for calling SmileCare. Have a great day!"
GOODBYE_ML = "സ്മൈൽകെയറിലേക്ക് വിളിച്ചതിന് നന്ദി. Have a great day!"


def _last_assistant_text(context) -> str:
    """The language of Sarah's last spoken reply decides the goodbye."""
    for message in reversed(context.get_messages()):
        if message.get("role") == "assistant":
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                text = " ".join(
                    p.get("text", "") for p in content if isinstance(p, dict)
                ).strip()
                if text:
                    return text
    return ""


async def handle_end_call(params: FunctionCallParams):
    logger.info("End call tool called")

    try:
        last_text = _last_assistant_text(params.context)
    except Exception as exc:
        logger.warning("Could not read Sarah's last reply: %s", exc)
        last_text = ""

    # English goodbye only if Sarah's last reply was in English.
    # Otherwise use Malayalam, the clinic's default language.
    if last_text and not _MALAYALAM.search(last_text):
        goodbye = GOODBYE_EN
    else:
        goodbye = GOODBYE_ML
    await params.result_callback(
        {"success": True},
        properties=FunctionCallResultProperties(run_llm=False),
    )

    # The goodbye goes first, then the end frame. Frames stay in order,
    # so the call closes only after the goodbye has been spoken.
    await params.llm.push_frame(TTSSpeakFrame(goodbye))
    await params.llm.push_frame(EndWorkerFrame(reason="Caller finished the call"))


END_CALL_TOOL = FunctionSchema(
    name="end_call",
    description=(
        "End the phone call. Use this when the caller says goodbye, says they "
        "need nothing else, or clearly asks to end the call or says they do "
        "not want to talk anymore, even in the middle of another task. "
        "Do not write a goodbye yourself, because the system speaks it. "
        "Never use it just because the caller is silent or paused."
    ),
    properties={},
    required=[],
    handler=handle_end_call,
)