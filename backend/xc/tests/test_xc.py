import asyncio
import json
from datetime import datetime
from unittest.mock import AsyncMock, Mock

import numpy as np
import pandas as pd
import pytest
from build_release import build
from glideator_xc import WeatherInputError, XCModel
from glideator_xc.model import TARGETS


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    path = tmp_path_factory.mktemp("release") / "model"
    build(path, "example/xc")
    return path


@pytest.fixture(scope="module")
def model(bundle):
    return XCModel.from_pretrained(bundle)


def test_hub_and_direct_onnx(bundle, monkeypatch):
    import huggingface_hub
    import onnxruntime as ort

    def snapshot(repo, **kwargs):
        assert repo == "example/xc" and kwargs["revision"] == "release"
        assert kwargs["local_files_only"]
        return str(bundle)

    monkeypatch.setattr(huggingface_hub, "snapshot_download", snapshot)
    m = XCModel.from_pretrained("example/xc", revision="release", local_files_only=True)
    assert m.search_sites("rana").iloc[0].site_id == 1
    w = m.example_weather()
    m.validate_weather(w)
    single = m.predict(
        site_id=1,
        date="2026-12-30",
        weather=w.drop(columns=["date", "site_id"]).iloc[::-1, ::-1],
    )
    session = ort.InferenceSession(str(bundle / "model.onnx"))
    with np.load(bundle / "examples/inputs.npz") as inputs:
        (actual,) = session.run(None, dict(inputs))
    expected = json.loads((bundle / "examples/predictions.json").read_text())[0]
    np.testing.assert_allclose(actual, single[TARGETS], atol=1e-6)
    np.testing.assert_allclose(actual[0], [expected[t] for t in TARGETS], atol=1e-6)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda w: w.iloc[:2], "weather_15"),
        (lambda w: pd.concat([w, w]), "one row"),
        (lambda w: w.assign(site_id=0), "Unknown"),
        (lambda w: w.assign(site_id=1.5), "integer"),
        (lambda w: w.assign(temperature_2m_k=np.inf), "temperature_2m_k"),
        (lambda w: w.drop(columns="pressure_sfc_pa"), "pressure_sfc_pa"),
        (lambda w: w.assign(hour_utc=[9, 12, 16]), "UTC"),
    ],
)
def test_bad_input(model, change, message):
    with pytest.raises(ValueError, match=message):
        model.predict_batch(change(model.example_weather()))


def test_dates(model):
    w = model.example_weather()
    with pytest.raises(WeatherInputError):
        model.predict(site_id=1, date="2026-12-29", weather=w)
    both = pd.concat([w.assign(date="2024-02-29"), w.assign(date="2024-03-02")])
    result = model.predict_batch(both)
    assert result.date.astype(str).tolist() == ["2024-02-29", "2024-03-02"]
    for i, day in enumerate(result.date):
        single = model.predict_batch(w.assign(date=day))
        np.testing.assert_allclose(
            single[TARGETS], result[TARGETS].iloc[[i]], atol=1e-6
        )


def test_production_parity(model, bundle):
    import net.io
    import net.preprocessing
    from gfs.fetch import get_col_order

    sites = model.sites
    assert len(sites) == 248
    w = model.example_weather().drop(columns=["site_id", "date"])
    sites["date"] = pd.to_datetime(["2024-02-29", "2024-03-02"] * 124)
    weather = sites[["site_id", "date"]].merge(w, how="cross")
    actual = model.predict_batch(weather)
    legacy = net.preprocessing.add_date_features(sites)
    fields = []
    for _, row in w.iterrows():
        values = {f"{k}_{int(row.hour_utc)}": row[k] for k in get_col_order()}
        fields.extend(values)
        legacy = legacy.join(pd.DataFrame(values, index=sites.index))
    expected = net.io.score_onnx(
        str(bundle / "model.onnx"),
        legacy,
        fields,
        ["latitude", "longitude", "altitude"],
        ["weekend", "year", "day_of_year_sin", "day_of_year_cos"],
        date_col="date",
    )
    pd.testing.assert_frame_equal(actual, expected, atol=1e-6, rtol=0)


def test_worker_persists_site_day(model, monkeypatch):
    from app.services import forecast

    sites = model.sites.iloc[:1]
    monkeypatch.setattr(forecast, "fetch_sites", AsyncMock(return_value=sites))
    w = model.example_weather()
    frames = []
    for h in [15, 9, 12]:
        row = w.loc[w.hour_utc == h].copy()
        row["ref_time"] = pd.Timestamp(f"2026-12-30 {h}:00")
        row.index = sites.set_index(["lat_gfs", "lon_gfs"]).index
        frames.append(row.drop(columns="site_id"))
    db = Mock(execute=AsyncMock())
    now = datetime(2026, 12, 30)
    joined = forecast.join_forecasts(frames)
    joined["ref_time"] = joined["ref_time_12"]
    asyncio.run(forecast.get_and_save_predictions(db, joined, now, now))
    db.execute.assert_awaited_once()
    db.add_all.assert_called_once()
    predictions = db.add_all.call_args.args[0]
    assert len(predictions) == 11
    assert all(p.site_id == 1 and p.date == now.date() for p in predictions)
    assert {p.metric: p.value for p in predictions} == pytest.approx(
        model.predict_batch(w)[TARGETS].iloc[0].to_dict(), abs=1e-6
    )


def test_cycle_and_cache(model, monkeypatch, tmp_path):
    import requests
    from glideator_xc import weather

    calls = []

    def get(url, params, timeout):
        calls.append(params["file"])
        response = requests.Response()
        response.status_code = 404 if len(calls) == 1 else 200
        response._content = b"GRIB7777"
        return response

    def read(path, sites, schema, valid, run):
        assert path.read_bytes() == b"GRIB7777"
        w = model.example_weather()
        return w[w.hour_utc == valid.hour].assign(date=valid.date()), run

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(weather, "_read", read)
    monkeypatch.setattr(weather, "sleep", lambda _: None)
    scores = model.forecast(1, "tomorrow", cache_dir=tmp_path)
    assert len(calls) == 4
    cached = model.forecast(
        1, "tomorrow", cache_dir=tmp_path, run=scores.attrs["gfs_run_utc"]
    )
    pd.testing.assert_frame_equal(scores, cached)
    assert len(calls) == 4
