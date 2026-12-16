import logging
import asyncio 
import os
from dotenv import load_dotenv
from sarvamai import AsyncSarvamAI
from app.agent.prompts import build_system_prompt



load_dotenv()
api_key=os.getenv("SARVAM_API_KEY")

if not api_key:
    raise ValueError("SARVAM_API_KEY not found")

client=AsyncSarvamAI(api_subscription_key=api_key)

logger = logging.getLogger(__name__)

async def generate_response(conversation_history):
    messages = build_messages(conversation_history)
    logger.info("Sending request to Sarvam")

    try:
        response = await asyncio.wait_for(
            client.chat.completions(
                model="sarvam-105b-conversations",
                messages=messages,
                temperature=0.6,
                top_p=1,
                max_tokens=150
            ),
            timeout=10
        )

        logger.info("Sarvam response received")

        return response.choices[0].message.content

    except asyncio.TimeoutError:
        logger.error("Sarvam request timed out")
        raise TimeoutError("Sarvam API request timed out") from None

    except Exception:
        logger.exception("Sarvam API request failed")
        raise

async def generate_classification(prompt: str):

    messages = [
        {
            "role": "system",
            "content": (
                "You are a call classification system. "
                "Return exactly one valid category name. "
                "Do not provide explanations."
            )
        },
        {
            "role": "user",
            "content": prompt
        }
    ]

    logger.info("Sending call classification request to Sarvam")

    try:
        response = await asyncio.wait_for(
            client.chat.completions(
                model="sarvam-105b-conversations",
                messages=messages,
                temperature=0,
                top_p=1,
                max_tokens=20
            ),
            timeout=10
        )

        result = response.choices[0].message.content.strip()

        logger.info("Call classification response: %s", result)

        return result

    except asyncio.TimeoutError:
        logger.error("Call classification request timed out")
        raise TimeoutError("Call classification timed out") from None

    except Exception:
        logger.exception("Call classification request failed")
        raise



def build_messages(conversation_history):
    return [
        {
            "role": "system",
            "content": build_system_prompt()
        },
        *conversation_history
    ]