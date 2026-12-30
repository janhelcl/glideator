"""Generate browser inputs from archived GFS 0.25 degree NetCDF subsets.
Run from the repository root with scipy and glideator-xc installed.
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.io import netcdf_file
from glideator_xc import XCModel

archive = Path("db/gfs_data/loaded")
model = XCModel.from_pretrained("backend/xc/dist/xc-model")
schema = model.weather_schema()
fields = sorted(schema, key=lambda k: schema[k]["position"])


def profile(day, sites):
    frames = []
    for cycle, lead in [(6, 3), (12, 0), (12, 3)]:
        path = archive / f"gfs.0p25.{day:%Y%m%d}{cycle:02d}.f{lead:03d}.grib2"
        with netcdf_file(path, mmap=False) as ds:
            v = ds.variables
            lat = [np.where(v["latitude"].data == y)[0].item() for y in sites.lat_gfs]
            lon = [
                np.where(v["longitude"].data % 360 == x % 360)[0].item()
                for x in sites.lon_gfs
            ]
            values = {}
            for key in fields:
                name = schema[key]["hist_name"]
                level = None
                if name not in v:
                    name, level = name.rsplit("_", 1)
                var = v[name]
                time = v[var.dimensions[0]]
                assert time.data.item() == lead and time.units.decode().endswith(
                    f"{day:%Y-%m-%d}T{cycle:02d}:00:00Z"
                )
                data = var.data[0]
                if level:
                    data = data[
                        np.where(v[var.dimensions[1]].data == int(level))[0].item()
                    ]
                values[key] = data[lat, lon]
            frames.append(
                pd.DataFrame(values).assign(
                    site_id=sites.site_id.values, date=day, hour_utc=cycle + lead
                )
            )
    return pd.concat(frames, ignore_index=True)


cases = [
    (82, "2025-06-09", "Switzerland", "Light winds", "sun"),
    (1, "2025-06-29", "Czechia", "Dry & breezy", "wind"),
    (133, "2025-05-08", "Italy", "Humid air", "cloud"),
    (182, "2025-08-08", "Slovenia", "Warm valley", "haze"),
]

if __name__ == "__main__":
    data = []
    for site_id, day, country, label, icon in cases:
        site = model.sites[model.sites.site_id == site_id]
        rows = profile(pd.Timestamp(day), site)
        assert np.isfinite(rows[fields]).all().all()
        tensors = model.onnx_inputs(model._prepare(rows))
        data.append(
            dict(
                name=site.name.item(),
                country=country,
                label=label,
                icon=icon,
                date=day,
                id=site_id,
                site=tensors["site"][0].tolist(),
                grid=[site.lat_gfs.item(), site.lon_gfs.item()],
                calendar=tensors["date"][0].tolist(),
                weather=rows[fields].values.tolist(),
                baseline=model.predict_batch(rows).values[0, 2:].tolist(),
            )
        )
    dest = Path(__file__).parent / "static"
    (dest / "cases.json").write_text(
        json.dumps(dict(fields=fields, cases=data), ensure_ascii=False, allow_nan=False)
    )
