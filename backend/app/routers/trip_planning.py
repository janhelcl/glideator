from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from .. import schemas
from ..database import get_db
from ..services import trip_planner_service

router = APIRouter()


@router.post("/plan-trip", response_model=schemas.TripPlanResponse)
async def plan_trip_endpoint(
    request: schemas.TripPlanRequest, db: AsyncSession = Depends(get_db)
):
    """Rank sites by aggregated flyability over the requested date range."""
    if request.start_date > request.end_date:
        raise HTTPException(
            status_code=400, detail="Start date cannot be after end date."
        )

    return await trip_planner_service.plan_trip_service(
        db=db,
        start_date=request.start_date,
        end_date=request.end_date,
        metric=request.metric,
        user_latitude=request.user_latitude,
        user_longitude=request.user_longitude,
        max_distance_km=request.max_distance_km,
        min_altitude_m=request.min_altitude_m,
        max_altitude_m=request.max_altitude_m,
        required_tags=request.required_tags,
        offset=request.offset,
        limit=request.limit,
    )
