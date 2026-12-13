"""Run with the deployed worker wheels and dependencies installed."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

pytest.importorskip("gfs")
import pandas as pd

from app import celery_app as worker
from app.database import engine
from app.models import Forecast, Prediction, Site
from app.services import forecast
from app.services.gfs_schedule import METRICS


async def test_absence_is_a_noop_but_worker_errors_propagate(monkeypatch):
    discover = Mock(return_value=None)
    monkeypatch.setattr(worker.gfs.utils, "find_latest_forecast_parameters", discover)
    queue = Mock()
    monkeypatch.setattr(worker, "chain", queue)
    await worker._check_and_trigger_forecast_processing_async()
    queue.assert_not_called()
    discover.side_effect = RuntimeError("listing failed")
    with pytest.raises(RuntimeError, match="listing failed"):
        await worker._check_and_trigger_forecast_processing_async()


async def test_only_missing_dates_are_dispatched(monkeypatch):
    midnight = datetime(2035, 1, 1)
    monkeypatch.setattr(worker.gfs.utils, "find_latest_forecast_parameters", lambda: (midnight, 0))

    async def sites(db):
        return pd.DataFrame({'site_id': [1, 2], 'lat_gfs': [45, 45], 'lon_gfs': [8, 8]})

    async def pending(db, cycle, days, ids, coordinates, now):
        assert cycle == midnight
        assert coordinates == [(45, 8)]
        return list(days)[1:3]

    monkeypatch.setattr(worker, "fetch_sites", sites)
    monkeypatch.setattr(worker, "pending_days", pending)
    queue = Mock()
    monkeypatch.setattr(worker, "chain", queue)
    await worker._check_and_trigger_forecast_processing_async()
    first, pause, last = queue.call_args.args
    assert first.args == (midnight, 0, [33, 36, 39], [45], [8])
    assert pause.args == (10,)
    assert last.args[2] == [57, 60, 63]
    queue.return_value.apply_async.assert_called_once()


def batch(cycle):
    frames = []
    for lead in worker.gfs.utils.forecast_days(cycle)[datetime(2035, 1, 2).date()]:
        values = {column: 1.0 for column in worker.gfs.fetch.get_col_order()}
        values.update(lat=45., lon=8., date=cycle.replace(hour=0), run=cycle.hour,
                      delta=lead, ref_time=cycle + timedelta(hours=lead))
        frames.append(pd.DataFrame([values]).to_dict())
    return frames


async def test_day_is_atomic_and_older_redeliveries_cannot_replace_it(monkeypatch):
    cycle = datetime(2035, 1, 1, 18)
    day = datetime(2035, 1, 2).date()
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint") as db:
                site = Site(name="GFS worker test", latitude=45, longitude=8, altitude=100,
                            lat_gfs=45, lon_gfs=8)
                db.add(site)
                await db.commit()
                # Only this site belongs to the single-cell grid in batch().
                monkeypatch.setattr(forecast.crud, "get_sites", AsyncMock(return_value=[site]))
                assert await forecast.process_forecasts(db, batch(cycle)) == cycle
                assert await forecast.process_forecasts(db, batch(cycle - timedelta(hours=6))) is None

                async def fail_after_predictions(db, *args):
                    await db.flush()
                    raise RuntimeError("grid failed")

                monkeypatch.setattr(forecast, "process_and_save_forecasts", fail_after_predictions)
                with pytest.raises(RuntimeError, match="grid failed"):
                    await forecast.process_forecasts(db, batch(cycle + timedelta(hours=6)))
                predictions = (await db.scalars(select(Prediction).where(Prediction.date == day))).all()
                assert {p.metric for p in predictions} == set(METRICS)
                assert {p.gfs_forecast_at for p in predictions} == {cycle}
                assert await db.scalar(select(Forecast.gfs_forecast_at).where(Forecast.date == day)) == cycle
        finally:
            await transaction.rollback()
