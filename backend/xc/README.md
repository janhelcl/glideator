# Glideator XC

Predict the probability that a site's best recorded flight exceeds each XC points threshold. Runs on CPU with ONNX Runtime. No database or training environment required.

## Try a saved forecast

Install from this checkout with `pip install ./backend/xc` or install the release wheel.
Use a release directory or replace the path with the Hugging Face model ID.

```python
from glideator_xc import XCModel

model = XCModel.from_pretrained("./xc-model")
print(model.search_sites("Rana"))
weather = model.example_weather()
print(model.predict_batch(weather))
```

For Hub downloads, pass `revision` to select a tag or commit and `local_files_only=True` to use an already cached snapshot.

## Supply your own weather

```python
import pandas as pd

weather = pd.read_csv("weather.csv")
model.validate_weather(weather)
print(model.predict(site_id=1, date="2026-12-30", weather=weather))
```

Use one row per valid UTC hour (9, 12, 15) and site-day. Copy the columns of
`model.example_weather()`. For one profile, site_id and date may be omitted from
the file. For multiple profiles, include both and use `model.predict_batch(weather)`.
Use integer IDs from `model.sites` and ISO dates. The result has one row per site-day,
in order of first appearance, with columns site_id, date, XC0, XC10 through XC100.

`model.weather_schema()` maps the 77 fields to GFS names and tensor positions.
Use kelvin, pascals for surface pressure, metres, wind components in m/s,
humidity in percent and precipitable water in kg/m². Pressure level suffixes use hPa.
Do not standardize values. The model performs scaling internally. Validation checks
structure and finite values. You must check units, grid location and forecast times.

## Live and archived GFS

Install with the `[gfs]` extra, for example `pip install './backend/xc[gfs]'`.

```python
scores = model.forecast([1, 2], date="tomorrow")
print(scores.attrs["gfs_run_utc"])
weather = model.fetch_weather(1, "tomorrow")
```

Dates and run times are UTC. The adapter tries up to three recent cycles, starting
with the latest possible 6-hour initialization. Pass `run="2026-12-30T00:00Z"`
to pin a cycle. NOMADS serves recent runs only. Requests are spaced ten seconds
apart and cached under ~/.cache/glideator-xc/gfs. Set `cache_dir` to change this
directory. Remove old files as needed. Group sites into one request to reduce traffic.

For local GFS 0.25° GRIB2 files containing the required variables at one valid
time per file, pass `files={9: "09.grib2", 12: "12.grib2", 15: "15.grib2"}`
to fetch_weather or forecast with the matching date. All three must share a run.
Use the filtered GFS pressure, surface, height and atmosphere fields described in
weather_schema.json. Downloaded data and local files use the same decoder.

XC50 estimates the probability of at least one recorded flight scoring strictly
more than 50 points. This includes pilot activity and reporting patterns. It is
unsuitable for flight safety decisions or estimating a specific pilot's odds.
Only catalogued launches have trained site embeddings.
