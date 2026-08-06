from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from src.core.config import settings


def hash_password(password: str) -> str:
    """
    Hashes a plain-text password using the bcrypt package directly.
    """
    pwd_bytes = password.encode("utf-8")
    # Generates a salt with default complexity (12 rounds)
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifies a plain-text password against a stored bcrypt hash.
    """
    try:
        pwd_bytes = plain_password.encode("utf-8")
        hashed_bytes = hashed_password.encode("utf-8")
        return bcrypt.checkpw(pwd_bytes, hashed_bytes)
    except (ValueError, TypeError, Exception):
        return False


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """
    Generates a signed JWT access token.
    :param subject: The unique identifier (e.g. user email) for the token owner.
    :param expires_delta: Optional custom lifetime duration.
    :return: Encoded JWT string.
    """
    now = datetime.now(UTC)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    claims = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "iss": settings.APP_NAME,
    }

    return jwt.encode(
        claims,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any] | None:
    """
    Decodes and validates a signed JWT access token.
    :param token: The JWT string to decode.
    :return: A dictionary of token claims if valid, otherwise None.
    """
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.APP_NAME,
        )
    except jwt.PyJWTError:
        return None
