"""Optional GFS 0.25 degree adapter. All times are UTC."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

import pandas as pd

from .model import HOURS, WeatherInputError, _day

URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"


def _params(run, lead, sites):
    levels = [
        f"{p}_mb"
        for p in (500, 550, 600, 650, 700, 750, 800, 850, 900, 925, 950, 975, 1000)
    ]
    levels += [f"{h}_m_above_ground" for h in (2, 10, 80, 100)]
    levels += ["surface", "entire_atmosphere_(considered_as_a_single_layer)"]
    return {
        "dir": f"/gfs.{run:%Y%m%d}/{run:%H}/atmos",
        "file": f"gfs.t{run:%H}z.pgrb2.0p25.f{lead:03}",
        **{
            f"var_{v}": "on"
            for v in ["DPT", "GUST", "HGT", "PRES", "PWAT", "RH", "TMP", "UGRD", "VGRD"]
        },
        **{f"lev_{level}": "on" for level in levels},
        "subregion": "",
        "toplat": sites.lat_gfs.max() + 0.5,
        "bottomlat": sites.lat_gfs.min() - 0.5,
        "leftlon": sites.lon_gfs.min() - 0.5,
        "rightlon": sites.lon_gfs.max() + 0.5,
    }


def _read(path, sites, schema, valid, run):
    import cfgrib
    import xarray as xr

    # Select the same grid cells as the worker even across the Greenwich meridian.
    lat = xr.DataArray(sites.lat_gfs.to_numpy(), dims="point")
    lon = xr.DataArray(sites.lon_gfs.to_numpy(), dims="point")
    fields = {}
    datasets = cfgrib.open_datasets(str(path), backend_kwargs={"indexpath": ""})
    try:
        for ds in datasets:
            if pd.Timestamp(ds.valid_time.values) != valid:
                raise WeatherInputError(f"{path}: expected valid time {valid} UTC")
            init = pd.Timestamp(ds.time.values)
            if run is not None and init != run:
                raise WeatherInputError(f"{path}: expected initialization {run} UTC")
            run = init
            grid = ds.assign_coords(longitude=(ds.longitude + 180) % 360 - 180)
            data = grid.sel(latitude=lat, longitude=lon)
            for name, array in data.data_vars.items():
                level = next(
                    (
                        k
                        for k in ("isobaricInhPa", "heightAboveGround")
                        if k in array.dims
                    ),
                    None,
                )
                if level:
                    for i, value in enumerate(array[level].values):
                        fields[f"{name}_{int(value)}"] = array.isel({level: i}).values
                elif array.dims == ("point",):
                    fields[name] = array.values
    finally:
        for ds in datasets:
            ds.close()
    try:
        frame = pd.DataFrame(
            {key: fields[info["grib_name"]] for key, info in schema.items()}
        )
    except KeyError as exc:
        raise WeatherInputError(f"{path}: missing GRIB field {exc}") from exc
    return frame.assign(
        site_id=sites.site_id, date=valid.date(), hour_utc=valid.hour
    ), run


def fetch(sites, date, schema, *, run=None, files=None, cache_dir=None):
    try:
        import cfgrib  # noqa: F401
        import requests
        import xarray  # noqa: F401
    except ImportError as exc:
        raise ImportError("Install glideator-xc[gfs] for GFS support") from exc

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    day = now.date() + timedelta(days=1) if date == "tomorrow" else _day(date)
    valid = {
        h: datetime.combine(day, datetime.min.time()).replace(hour=h) for h in HOURS
    }
    if run is not None:
        run = pd.Timestamp(run)
        if run.tz is not None:
            run = run.tz_convert("UTC").tz_localize(None)
        if run != run.floor("6h"):
            raise ValueError("GFS run must start at 00, 06, 12 or 18 UTC")
    if files is not None:
        if set(files) != set(HOURS):
            raise WeatherInputError("Supply files keyed by 9, 12, 15 UTC")
        rows = []
        for h in HOURS:
            frame, run = _read(files[h], sites, schema, valid[h], run)
            rows.append(frame)
        result = pd.concat(rows, ignore_index=True)
        result.attrs["gfs_run_utc"] = run.isoformat() + "Z"
        return result

    latest = pd.Timestamp(min(now, valid[9])).floor("6h")
    cycles = (
        [run]
        if run is not None
        else [latest - timedelta(hours=6 * i) for i in range(3)]
    )
    folder = Path(cache_dir or Path.home() / ".cache/glideator-xc/gfs")
    folder.mkdir(parents=True, exist_ok=True)
    requested = False
    last_error = None
    for cycle in cycles:
        paths = {}
        for h, timestamp in valid.items():
            lead = int((timestamp - cycle).total_seconds() // 3600)
            if not 0 <= lead <= 384:
                raise ValueError("Requested day is outside the GFS forecast horizon")
            params = _params(cycle, lead, sites)
            path = folder / (sha256(str(params).encode()).hexdigest() + ".grib2")
            if not path.exists():
                if requested:
                    sleep(10)  # Space out successive NOMADS filter requests.
                requested = True
                response = requests.get(URL, params=params, timeout=(10, 90))
                if response.status_code in (403, 404) or (
                    response.ok and not response.content.startswith(b"GRIB")
                ):
                    last_error = f"{cycle} UTC +{lead}h: HTTP {response.status_code} {response.text[:150]}"
                    break
                response.raise_for_status()
                if not response.content.endswith(b"7777"):
                    raise WeatherInputError(f"Incomplete GFS download for {timestamp}")
                with NamedTemporaryFile(dir=folder, delete=False) as tmp:
                    tmp.write(response.content)
                Path(tmp.name).replace(path)
            paths[h] = path
        else:
            return fetch(sites, day, schema, run=cycle, files=paths)
    raise WeatherInputError(f"No complete GFS cycle for {day}. {last_error}")
