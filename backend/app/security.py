from datetime import datetime, timedelta, timezone
import uuid
import secrets
from typing import Optional

import jwt
from passlib.context import CryptContext
import os


pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def normalize_email(email: str) -> str:
    return email.strip().lower()


_local_secret = secrets.token_urlsafe(32)


def get_app_env() -> str:
    return os.getenv("APP_ENV", os.getenv("ENV", "development")).strip().lower()


def is_production() -> bool:
    return get_app_env() in {"prod", "production"}


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY")
    if secret:
        if is_production() and len(secret.strip().encode()) < 32:
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes in production")
        return secret
    if is_production():
        raise RuntimeError("JWT_SECRET_KEY must be set in production")
    # Development-only fallback for local iteration.
    return _local_secret


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(subject: str, expires_minutes: int = 15) -> str:
    to_encode = {
        "sub": subject,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=expires_minutes),
        "typ": "access",
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(to_encode, get_jwt_secret(), algorithm="HS256")


def create_refresh_token(subject: str, expires_days: int = 30) -> str:
    to_encode = {
        "sub": subject,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(days=expires_days),
        "typ": "refresh",
    }
    return jwt.encode(to_encode, get_jwt_secret(), algorithm="HS256")


def decode_token(token: str, *, expected_type: str = "access") -> Optional[dict]:
    try:
        payload = jwt.decode(
            token, get_jwt_secret(), algorithms=["HS256"],
            options={"require": ["exp", "sub", "iat"]},
        )
        if payload.get("typ") != expected_type or not 0 < int(payload["sub"]) <= 2**31 - 1:
            return None
        return payload
    except Exception:
        return None


def get_access_token_exp_minutes() -> int:
    try:
        return int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
    except Exception:
        return 15


def get_refresh_token_exp_days() -> int:
    try:
        return int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "30"))
    except Exception:
        return 30


def is_cookie_secure() -> bool:
    if is_production():
        return True
    value = os.getenv("JWT_COOKIE_SECURE")
    if value is not None:
        return value.lower() == "true"
    return False


