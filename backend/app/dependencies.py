from typing import Optional

from fastapi import Depends, Header, HTTPException, Request

from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_db
from .models import User
from .security import decode_token


async def require_user_id(authorization: Optional[str] = Header(default=None), db: AsyncSession = Depends(get_db)) -> int:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")

    payload = decode_token(authorization.split(" ", 1)[1])
    if not payload or payload.get("typ") == "refresh":
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid token")
    return user.user_id


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
