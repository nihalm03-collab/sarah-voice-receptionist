import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import (
    ACCESS_TOKEN_MINUTES,
    AUTH_ENABLED,
    DUMMY_HASH,
    clear_session_cookie,
    create_access_token,
    get_current_user,
    set_session_cookie,
    verify_password,
)
from app.database.connection import get_db
from app.models.user import User

router = APIRouter(prefix="/api/auth", tags=["Auth"])

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60
_failed: dict[str, list[float]] = {}  # in memory, resets on restart


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class MeResponse(BaseModel):
    email: str
    role: str
    clinic_id: int
    auth_enabled: bool


def _attempt_key(request: Request, email: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}|{email}"


def _check_locked(key: str) -> None:
    now = time.time()
    recent = [t for t in _failed.get(key, []) if now - t < WINDOW_SECONDS]
    _failed[key] = recent
    if len(recent) >= MAX_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again later.",
        )


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower()
    key = _attempt_key(request, email)
    _check_locked(key)

    user = db.query(User).filter(User.email == email).first()

    # Always verify against a hash, so timing doesn't reveal valid emails.
    valid = verify_password(
        body.password, user.password_hash if user else DUMMY_HASH
    )

    if user is None or not valid or not user.is_active:
        _failed.setdefault(key, []).append(time.time())
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    _failed.pop(key, None)

    token = create_access_token(user)
    set_session_cookie(response, token)

    return TokenResponse(
        access_token=token,  # browsers use the cookie, scripts can use this
        expires_in=ACCESS_TOKEN_MINUTES * 60,
    )


@router.post("/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"status": "signed out"}


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(get_current_user)):
    return MeResponse(
        email=user.email,
        role=user.role,
        clinic_id=user.clinic_id,
        auth_enabled=AUTH_ENABLED,
    )