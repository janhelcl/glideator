import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..cache import get_redis_client
from ..database import get_db
from .. import models, schemas
from ..dependencies import client_ip, require_user_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/feedback", tags=["Feedback"])

RATE_LIMIT_FEEDBACK_WINDOW_MINUTES = "RATE_LIMIT_FEEDBACK_WINDOW_MINUTES"
RATE_LIMIT_FEEDBACK_MAX_PER_IP = "RATE_LIMIT_FEEDBACK_MAX_PER_IP"
RATE_LIMIT_FEEDBACK_MAX_PER_USER = "RATE_LIMIT_FEEDBACK_MAX_PER_USER"


def _apply_feedback_rate_limit(*, ip: str, user_id: int) -> None:
    window_sec = int(os.getenv(RATE_LIMIT_FEEDBACK_WINDOW_MINUTES, "60")) * 60
    max_ip = int(os.getenv(RATE_LIMIT_FEEDBACK_MAX_PER_IP, "10"))
    max_user = int(os.getenv(RATE_LIMIT_FEEDBACK_MAX_PER_USER, "10"))
    try:
        rc = get_redis_client()
        keys_limits = [
            (f"feedback:submit:ip:{ip}", max_ip),
            (f"feedback:submit:user:{user_id}", max_user),
        ]
        for key, max_count in keys_limits:
            current = rc.incr(key)
            if current == 1:
                rc.expire(key, window_sec)
            if current > max_count:
                raise HTTPException(
                    status_code=429,
                    detail="Too many feedback submissions. Try again later.",
                )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Feedback rate limiting unavailable")


@router.post("/submit", response_model=schemas.FeedbackCreated)
async def submit_feedback(
    request: Request,
    payload: schemas.FeedbackCreate,
    user_id: int = Depends(require_user_id),
    db: AsyncSession = Depends(get_db),
):
    _apply_feedback_rate_limit(ip=client_ip(request), user_id=user_id)
    row = models.FeedbackSubmission(
        message=payload.message,
        user_id=user_id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    logger.info("Feedback submitted id=%s user_id=%s", row.id, user_id)
    return schemas.FeedbackCreated()
