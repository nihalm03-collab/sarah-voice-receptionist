import logging

from app.services.sarvam_service import generate_classification

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {
    "NEW_APPOINTMENT",
    "EXISTING_APPOINTMENT",
    "GENERAL_ENQUIRY",
    "HUMAN_CALLBACK",
    "TOOTH_PAIN_URGENT",
    "EMERGENCY",
    "OTHER",
}


def build_classification_prompt(transcript: list) -> str:

    conversation = "\n".join(
        f"{message['role']}: {message['content']}"
        for message in transcript
    )

    return f"""
Classify the caller's primary reason for contacting SmileCare Dental Clinic.

Choose exactly one category:

NEW_APPOINTMENT
EXISTING_APPOINTMENT
GENERAL_ENQUIRY
HUMAN_CALLBACK
TOOTH_PAIN_URGENT
EMERGENCY
OTHER

Rules:
- Focus primarily on the caller's messages.
- A routine appointment request, including ordinary tooth pain, is NEW_APPOINTMENT.
- Severe or unbearable tooth pain, significant swelling, or heavy bleeding is TOOTH_PAIN_URGENT.
- Difficulty breathing or swallowing is EMERGENCY.
- Existing booking changes or status requests are EXISTING_APPOINTMENT.
- General questions about the clinic are GENERAL_ENQUIRY.
- Requests to speak with a staff member are HUMAN_CALLBACK.
- Unrelated or unclear calls are OTHER.
- Do not classify ordinary tooth pain as urgent without clear evidence of severe symptoms.
- Return only the category name.

Conversation:
{conversation}
"""


async def classify_call(transcript: list) -> str:

    prompt = build_classification_prompt(transcript)

    result = await generate_classification(prompt)

    category = result.strip().upper()

    if category not in VALID_CATEGORIES:
        # The model's raw reply is not logged: it could echo caller details.
        logger.warning("Invalid classification returned (%d chars); using OTHER", len(result or ""))
        return "OTHER"

    return category