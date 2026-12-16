import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.user import User

load_dotenv()

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 8 * 60  # one clinic working day
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "true").strip().lower() != "false"
COOKIE_SECURE = (
    os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
)

COOKIE_NAME = "sarah_session"
CSRF_HEADER = "x-sarah-csrf"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

password_hasher = PasswordHash.recommended()
DUMMY_HASH = password_hasher.hash("not-a-real-password")
bearer_scheme = HTTPBearer(auto_error=False)


def check_auth_config() -> None:
    """Fail at startup if login is on but the signing key is weak or missing."""
    if not AUTH_ENABLED:
        return
    secret = os.getenv("JWT_SECRET_KEY", "")
    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY is missing or shorter than 32 characters"
        )


def _secret() -> str:
    return os.environ["JWT_SECRET_KEY"]


def hash_password(plain: str) -> str:
    return password_hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hasher.verify(plain, hashed)


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "clinic_id": user.clinic_id,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=ACCESS_TOKEN_MINUTES * 60,
        httponly=True,        # JavaScript cannot read it
        secure=COOKIE_SECURE,  # HTTPS only in production
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not AUTH_ENABLED:
        # Development only. Never run with AUTH_ENABLED=false when public.
        return User(
            id=0, email="dev@local", password_hash="", role="owner",
            clinic_id=1, is_active=True,
        )

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # A bearer header wins (scripts, tests). Otherwise use the cookie.
    from_cookie = False
    if credentials is not None:
        token = credentials.credentials
    else:
        token = request.cookies.get(COOKIE_NAME)
        from_cookie = token is not None

    if token is None:
        raise unauthorized

    # Cookie sessions need a custom header on changing requests. A page on
    # another site cannot add it, which blocks forged requests (CSRF).
    if (
        from_cookie
        and request.method not in SAFE_METHODS
        and request.headers.get(CSRF_HEADER) != "1"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing CSRF header",
        )

    try:
        payload = jwt.decode(token, _secret(), algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise unauthorized

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized

    return user