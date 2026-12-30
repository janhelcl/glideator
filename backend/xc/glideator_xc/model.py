"""The production XC tensor contract and its public DataFrame interface."""

import hashlib
import json
import unicodedata
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd

HOURS = (9, 12, 15)
TARGETS = [f"XC{i}" for i in range(0, 101, 10)]
SITE = ["latitude", "longitude", "altitude"]
KEY = ["site_id", "date"]


class WeatherInputError(ValueError):
    """Weather observations do not cover the requested site-day."""


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _normalize(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(c)
    )


class XCModel:
    def __init__(self, path, sites, schema):
        self._sites = sites.set_index("site_id", verify_integrity=True)
        self._schema = deepcopy(schema)
        self._fields = sorted(schema, key=lambda k: schema[k]["position"])
        if [schema[k]["position"] for k in self._fields] != list(range(77)):
            raise ValueError("Expected 77 ordered weather features")
        self._session = ort.InferenceSession(
            str(path), providers=["CPUExecutionProvider"]
        )
        self._example = None

    @classmethod
    def from_pretrained(cls, source, *, revision=None, local_files_only=False):
        """Load a local release directory or download one consistent Hub snapshot."""
        root = Path(source).expanduser()
        if not root.is_dir():
            from huggingface_hub import snapshot_download

            root = Path(
                snapshot_download(
                    str(source),
                    revision=revision,
                    local_files_only=local_files_only,
                    allow_patterns=[
                        "config.json",
                        "model.onnx",
                        "sites.csv",
                        "weather_schema.json",
                        "examples/weather.csv",
                    ],
                )
            )
        config = json.loads((root / "config.json").read_text())
        if config["schema_version"] != 1 or config["targets"] != TARGETS:
            raise ValueError("Unsupported XC model contract")
        for name in ("model.onnx", "sites.csv", "weather_schema.json"):
            if (
                hashlib.sha256((root / name).read_bytes()).hexdigest()
                != config["sha256"][name]
            ):
                raise ValueError(f"Checksum mismatch for {name}")
        model = cls(
            root / "model.onnx",
            pd.read_csv(root / "sites.csv"),
            json.loads((root / "weather_schema.json").read_text()),
        )
        model._example = root / "examples/weather.csv"
        return model

    @property
    def sites(self):
        return self._sites.reset_index()

    def search_sites(self, query):
        sites = self.sites
        return sites[
            sites.name.map(_normalize).str.contains(_normalize(query), regex=False)
        ]

    def weather_schema(self):
        return deepcopy(self._schema)

    def example_weather(self):
        if self._example is None:
            raise ValueError(
                "Load a release with from_pretrained() to get example data"
            )
        return pd.read_csv(self._example)

    def _lookup(self, ids):
        unknown = set(ids) - set(self._sites.index)
        if unknown or not pd.api.types.is_integer_dtype(ids):
            raise ValueError(
                f"Expected supported integer site IDs. Unknown IDs: {unknown}"
            )
        return self._sites.loc[ids].reset_index()

    def _prepare(self, weather):
        if weather.empty or not weather.columns.is_unique:
            raise WeatherInputError(
                "Expected nonempty weather with unique column names"
            )
        missing = set(KEY + ["hour_utc"] + self._fields) - set(weather)
        if missing:
            raise WeatherInputError("Missing columns: " + ", ".join(sorted(missing)))
        frame = weather[KEY + ["hour_utc"] + self._fields].copy()
        frame["date"] = frame.date.map(_day)
        index = KEY + ["hour_utc"]
        if frame.duplicated(index).any() or not frame.hour_utc.isin(HOURS).all():
            raise WeatherInputError(
                "Expected one row per site/date at each UTC hour 9, 12, 15"
            )
        keys = frame[KEY].drop_duplicates(ignore_index=True)
        sites = self._lookup(keys.site_id)
        result = pd.concat([keys, sites[SITE]], axis=1)
        for h in HOURS:
            part = frame.loc[frame.hour_utc == h].set_index(KEY)[self._fields]
            part = part.reindex(pd.MultiIndex.from_frame(keys)).reset_index(drop=True)
            result = pd.concat([result, part.add_suffix(f"_{h}")], axis=1)
        return result

    def validate_weather(self, weather):
        """Check a batch or a single anonymous three-row profile."""
        if not set(KEY).intersection(weather):
            weather = weather.assign(site_id=self._sites.index[0], date=date.today())
        self.onnx_inputs(self._prepare(weather))

    def predict(self, *, site_id, date, weather):
        """Score one site-day. Anonymous profiles need only hour_utc and weather."""
        day = _day(date)
        if ("site_id" in weather and not weather.site_id.eq(site_id).all()) or (
            "date" in weather and not weather.date.map(_day).eq(day).all()
        ):
            raise WeatherInputError(
                "Weather site/date differs from requested site/date"
            )
        return self.predict_batch(weather.assign(site_id=site_id, date=day))

    def predict_batch(self, weather):
        return self.predict_wide(self._prepare(weather))

    def onnx_inputs(self, frame):
        """Build tensors from Parra Glideator's joined site-day rows."""
        self._lookup(frame.site_id)
        days = pd.to_datetime(frame.date)
        if days.isna().any():
            raise WeatherInputError("Missing date")
        phase = 2 * np.pi * days.dt.dayofyear / 365.25
        inputs = {
            "site_id": frame.site_id.to_numpy(dtype=np.int64),
            "date": np.column_stack(
                [days.dt.weekday >= 5, days.dt.year, np.sin(phase), np.cos(phase)]
            ).astype(np.float32),
        }
        groups = {
            "site": SITE,
            **{f"weather_{h}": [f"{k}_{h}" for k in self._fields] for h in HOURS},
        }
        for name, columns in groups.items():
            try:
                values = frame[columns].to_numpy(dtype=np.float32)
            except (TypeError, ValueError, KeyError) as exc:
                raise WeatherInputError(f"Invalid {name}: {exc}") from exc
            bad = ~np.isfinite(values)
            if bad.any():
                row, col = np.argwhere(bad)[0]
                raise WeatherInputError(
                    f"Missing or non-finite {columns[col]} at row {row} ({name})"
                )
            inputs[name] = values
        return inputs

    def predict_wide(self, frame):
        inputs = self.onnx_inputs(frame)
        (values,) = self._session.run(["predictions"], inputs)
        result = frame[KEY].reset_index(drop=True).copy()
        result["date"] = result.date.map(_day)
        return pd.concat([result, pd.DataFrame(values, columns=TARGETS)], axis=1)

    def fetch_weather(self, site_id, date, **options):
        """Fetch GFS data, or supply files={9: path, 12: path, 15: path}."""
        from .weather import fetch

        ids = pd.Series(np.atleast_1d(site_id))
        if ids.empty or ids.duplicated().any():
            raise ValueError("Provide one or more distinct site IDs")
        weather = fetch(self._lookup(ids), date, self._schema, **options)
        self.validate_weather(weather)
        return weather

    def forecast(self, site_id, date="tomorrow", **options):
        weather = self.fetch_weather(site_id, date, **options)
        results = self.predict_batch(weather)
        results.attrs.update(weather.attrs)
        return results
