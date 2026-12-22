import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.api.routes.appointment_requests import router as appointment_requests_router
from app.api.routes.auth import router as auth_router
from app.api.routes.calls import router as calls_router
from app.api.routes.chat import router as chat_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.patients import router as patient_router
from app.api.routes.webrtc import router as webrtc_router
from app.core.logging_config import configure_logging
from app.core.security import AUTH_ENABLED, check_auth_config, get_current_user
from app.database.connection import create_tables
from app.models.appointment_request import AppointmentRequest
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient
from app.models.user import User

configure_logging()  # INFO by default; LOG_LEVEL overrides. DEBUG logs contain caller speech.
logger = logging.getLogger(__name__)

IS_PRODUCTION = os.getenv("ENVIRONMENT", "development").lower() == "production"


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_auth_config()
    if not AUTH_ENABLED:
        logger.warning(
            "AUTH IS DISABLED (AUTH_ENABLED=false). Never run like this "
            "when the app is reachable from the internet."
        )
    create_tables()
    yield


app = FastAPI(
    title="Sarah - AI Virtual Receptionist",
    description="AI receptionist for SmileCare Dental Clinic",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

# Every router below requires a valid login.
protected = [Depends(get_current_user)]

app.include_router(patient_router, dependencies=protected)
app.include_router(chat_router, dependencies=protected)
app.include_router(appointment_requests_router, dependencies=protected)
app.include_router(calls_router, dependencies=protected)
app.include_router(dashboard_router, dependencies=protected)
app.include_router(webrtc_router, dependencies=protected)

# Public on purpose: login, logout and the session check.
app.include_router(auth_router)

# The phone websocket is not included until a telephony provider is chosen.


@app.get("/", tags=["System"])
async def root():
    return {
        "message": "Sarah is running!",
        "clinic": "SmileCare Dental Clinic",
        "status": "online"
    }


@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "healthy"}