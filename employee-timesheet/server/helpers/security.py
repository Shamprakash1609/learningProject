from datetime import datetime, timedelta, timezone
import uuid
import bcrypt
import jwt

from helpers.config import settings


def hash_password(plain_text: str) -> str:
    """Hash a password using bcrypt with a freshly generated salt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_text.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_text: str, hashed_text: str) -> bool:
    """Verify plaintext against a stored bcrypt hash."""
    if not plain_text or not hashed_text:
        return False
    return bcrypt.checkpw(plain_text.encode("utf-8"), hashed_text.encode("utf-8"))


def create_access_token(user_id: int, email: str, role: str) -> tuple[str, datetime]:
    """Generate a signed HS256 JWT access token and return (token, expires_at_utc_naive)."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.ACCESS_TOKEN_SECRET, algorithm="HS256")
    return token, expires_at.replace(tzinfo=None)


def create_refresh_token(user_id: int) -> tuple[str, datetime]:
    """Generate a signed HS256 JWT refresh token and return (token, expires_at_utc_naive)."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "type": "refresh",
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.REFRESH_TOKEN_SECRET, algorithm="HS256")
    return token, expires_at.replace(tzinfo=None)


def decode_access_token(token: str) -> dict:
    """Decode and validate an access JWT."""
    return jwt.decode(token, settings.ACCESS_TOKEN_SECRET, algorithms=["HS256"])


def decode_refresh_token(token: str) -> dict:
    """Decode and validate a refresh JWT."""
    return jwt.decode(token, settings.REFRESH_TOKEN_SECRET, algorithms=["HS256"])
