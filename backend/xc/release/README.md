---
license: mit
library_name: onnx
pipeline_tag: tabular-classification
tags:
- onnx
- paragliding
- weather
- multi-label-classification
---
# Glideator XC

Estimate cross-country paragliding potential for 248 European launches using
GFS weather profiles. This is the CPU ONNX model used by [Parra Glideator](https://www.parra-glideator.com/).

The model weights, site catalogue and Python package are released under the [MIT License](LICENSE).

## Reproduce a prediction

Install `glideator-xc` from the [package source](https://github.com/janhelcl/glideator/tree/main/backend/xc)
or its release wheel. The sample contains GFS weather for Raná, Czechia,
from the 2026-12-30 00 UTC cycle, valid at 09, 12 and 15 UTC.

```python
from glideator_xc import XCModel

model = XCModel.from_pretrained("OWNER/xc")
weather = model.example_weather()
print(model.predict_batch(weather))
```

Compare with [expected predictions](examples/predictions.json). For your own CSV,
use the [sample columns](examples/weather.csv) and pass a pandas DataFrame to
`predict_batch`. For live NOAA forecasts, install the package with the gfs extra.

```python
print(model.search_sites("Rana"))
print(model.forecast(site_id=1, date="tomorrow"))
```

## Interpretation and limitations

XC0 through XC100 estimate the probability that the maximum recorded XC score at
this launch on this day is strictly greater than 0, 10, …, 100 points respectively.
A day with no logged flights contributes zero points. The labels come from
XContest flight records aggregated by launch and date. Site popularity, calendar
effects, participation and reporting bias influence scores. They do not measure
kilometres, personal success or flight safety. Never use these scores for a
go/no-go decision. Independent outputs can occasionally violate threshold ordering.

The network combines a learned site embedding, static and date features and
three weather profiles using cross and dense layers. Use only [listed sites](sites.csv).
The model cannot infer an embedding for a new launch. Different weather products,
regions, forecast lead times or shifts in pilot behaviour may change performance.

## Tensor interface

For direct ONNX Runtime use, load [inputs.npz](examples/inputs.npz) with NumPy
and pass its arrays as a dictionary to session.run. All inputs are float32 except
site_id. Output predictions has shape (N, 11) in [config](config.json) order.

| Input | Shape | Values |
| --- | --- | --- |
| weather_9, weather_12, weather_15 | each (N, 77) | Raw GFS values in [schema position order](weather_schema.json), valid UTC hours |
| site | (N, 3) | Latitude and longitude in degrees, altitude in metres |
| site_id | (N,) | int64 catalogue ID |
| date | (N, 4) | Weekend flag, year, sine and cosine of 2π × one-based day of year / 365.25 |

Use the site's lat_gfs and lon_gfs for GFS sampling. Temperature is in K,
pressure in Pa, wind in m/s, heights in m, humidity in percent and precipitable
water in kg/m². Scaling is embedded. The [example CSV](examples/weather.csv)
contains extracted NOAA GFS data.

## Retrospective evaluation

For 82,584 site-days from January through November 2024, the archived benchmark
reports macro ROC AUC 0.9501, Brier score 0.04547 and binary cross-entropy 0.1477.
The [report](evaluation.json) identifies the exact ONNX weights and per-threshold
metrics. The production training cutoff is unverified, so these numbers cannot
establish out-of-sample performance or calibration on future forecasts.
