from typing import Optional

from fastapi import Header, HTTPException, Request

from .security import decode_token


async def require_user_id(authorization: Optional[str] = Header(default=None)) -> int:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")

    payload = decode_token(authorization.split(" ", 1)[1])
    if not payload or payload.get("typ") == "refresh":
        raise HTTPException(status_code=401, detail="Invalid token")
    try:
        return int(payload.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token") from None


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")
