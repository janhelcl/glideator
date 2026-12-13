"""Plan GFS updates from committed days, including interrupted older imports."""

from datetime import datetime, timedelta
from typing import get_args

from sqlalchemy import func, select, tuple_

from ..models import Forecast, Prediction
from ..schemas import XcMetric

METRICS = get_args(XcMetric)
CHECK_INTERVAL = timedelta(minutes=10)


async def pending_days(db, cycle, days, site_ids, coordinates, now):
    """Return missing dates for this cycle without rolling back newer data."""
    if not site_ids or not coordinates:
        raise ValueError("No sites configured for GFS processing")

    newest, last_write = (await db.execute(
        select(func.max(Prediction.gfs_forecast_at), func.max(Prediction.computed_at))
        .where(Prediction.date.in_(days), Prediction.gfs_forecast_at >= cycle)
    )).one()
    if newest is not None and newest > cycle:
        return []
    # The seven-day Celery chain may still be running at the next poll.
    # Resume only after a full interval without a newly committed day.
    if last_write is not None and now - last_write < CHECK_INTERVAL:
        return []

    predicted = set(await db.scalars(
        select(Prediction.date)
        .where(Prediction.date.in_(days), Prediction.gfs_forecast_at == cycle,
               Prediction.site_id.in_(site_ids), Prediction.metric.in_(METRICS))
        .group_by(Prediction.date)
        .having(func.count() == len(site_ids) * len(METRICS))
    ))
    weather = set(await db.scalars(
        select(Forecast.date)
        .where(Forecast.date.in_(days), Forecast.gfs_forecast_at == cycle,
               tuple_(Forecast.lat_gfs, Forecast.lon_gfs).in_(coordinates))
        .group_by(Forecast.date)
        .having(func.count() == len(coordinates))
    ))
    return [day for day in days if day not in predicted or day not in weather]
