from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from typing import List

from ..database import get_db
from .. import models, schemas
from ..dependencies import require_user_id


router = APIRouter(prefix="/users/me/favorites", tags=["Favorites"])


@router.get("", response_model=List[int])
async def list_favorites(
    user_id: int = Depends(require_user_id), db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(models.UserFavorite.site_id).where(
            models.UserFavorite.user_id == user_id
        )
    )
    return [row[0] for row in result.all()]


@router.post("")
async def add_favorite(
    req: schemas.FavoriteRequest,
    user_id: int = Depends(require_user_id),
    db: AsyncSession = Depends(get_db),
):
    # Upsert-like behavior: ignore if exists
    existing = await db.get(
        models.UserFavorite, {"user_id": user_id, "site_id": req.site_id}
    )
    if not existing:
        fav = models.UserFavorite(user_id=user_id, site_id=req.site_id)
        db.add(fav)
        await db.commit()
    return {"ok": True}


@router.delete("/{site_id}")
async def remove_favorite(
    site_id: int,
    user_id: int = Depends(require_user_id),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(models.UserFavorite).where(
            models.UserFavorite.user_id == user_id,
            models.UserFavorite.site_id == site_id,
        )
    )
    await db.commit()
    return {"ok": True}
