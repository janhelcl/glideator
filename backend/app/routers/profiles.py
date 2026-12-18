from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from .. import models, schemas
from ..dependencies import require_user_id


router = APIRouter(prefix="/users/me", tags=["Profiles"])


@router.get("/profile", response_model=schemas.UserProfileOut)
async def get_profile(
    user_id: int = Depends(require_user_id), db: AsyncSession = Depends(get_db)
):
    profile = await db.get(models.UserProfile, user_id)
    if profile is None:
        return schemas.UserProfileOut(user_id=user_id, preferred_metric="XC0")
    return schemas.UserProfileOut.model_validate(profile, from_attributes=True)


@router.patch("/profile", response_model=schemas.UserProfileOut)
async def update_profile(
    payload: schemas.UserProfileUpdate,
    user_id: int = Depends(require_user_id),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(models.UserProfile, user_id)
    if not profile:
        profile = models.UserProfile(user_id=user_id)
        db.add(profile)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return schemas.UserProfileOut.model_validate(profile, from_attributes=True)
