from datetime import datetime, timedelta

from app.database import AsyncSessionLocal
from app.models import Forecast, Prediction, Site
from app.services.gfs_schedule import CHECK_INTERVAL, METRICS, pending_days


async def test_resume_only_missing_or_incomplete_days():
    cycle = datetime(2035, 1, 1, 6)
    days = [cycle.date() + timedelta(days=i) for i in range(7)]
    async with AsyncSessionLocal() as db:
        site = Site(name="GFS resume test", latitude=45, longitude=8, altitude=100, lat_gfs=45, lon_gfs=8)
        db.add(site)
        await db.flush()
        args = (db, cycle, days, [site.site_id], [(45, 8)])
        assert await pending_days(*args, cycle) == days
        for day in days[:-1]:
            for metric in METRICS:
                if day == days[1] and metric == 'XC0':
                    continue
                db.add(Prediction(
                    site_id=site.site_id, date=day, metric=metric, value=0,
                    computed_at=cycle, gfs_forecast_at=cycle,
                ))
            if day != days[3]:
                db.add(Forecast(
                    date=day, lat_gfs=45, lon_gfs=8, forecast_9={}, forecast_12={}, forecast_15={},
                    computed_at=cycle, gfs_forecast_at=cycle,
                ))
        await db.flush()
        assert await pending_days(*args, cycle + timedelta(minutes=5)) == []
        assert await pending_days(*args, cycle + CHECK_INTERVAL) == [days[1], days[3], days[6]]
        # An upstream fallback must never displace a newer cycle.
        assert await pending_days(db, cycle - timedelta(hours=6), days, [site.site_id], [(45, 8)],
                                  cycle + CHECK_INTERVAL) == []
