import requests
import logging
import re
from datetime import datetime, timedelta, timezone

import numpy as np


logger = logging.getLogger(__name__)


def round_to_nearest_quarter(arr):
    """
    Rounds the elements of the input array to the nearest quarter (0.25).

    Parameters:
    arr (array-like): Input array to be rounded.

    Returns:
    numpy.ndarray: Array with elements rounded to the nearest quarter.
    """
    arr = np.array(arr)
    return np.round(arr / 0.25) * 0.25


def gfs_lat(lat):
    """
    Rounds the latitude to the nearest quarter.

    Parameters:
    lat (float or array-like): Latitude value(s) to be rounded.

    Returns:
    float or numpy.ndarray: Rounded latitude value(s).
    """
    return round_to_nearest_quarter(lat)


def gfs_lon(lon):
    """
    Rounds the longitude to the nearest quarter and adjusts for negative values.

    Parameters:
    lon (float or array-like): Longitude value(s) to be rounded.

    Returns:
    float or numpy.ndarray: Rounded and adjusted longitude value(s).
    """
    lon = round_to_nearest_quarter(lon)
    if lon < 0:
        lon += 360
    return lon


def forecast_days(cycle):
    """Map each target UTC day to its 09, 12 and 15 UTC forecast hours."""
    first = find_delta(cycle.hour, 9)
    return {
        (cycle + timedelta(hours=lead)).date(): [lead, lead + 3, lead + 6]
        for lead in range(first, first + 7 * 24, 24)
    }


def cycle_ready(cycle):
    """Require both the GRIB and its filter index for every required hour."""
    url = (
        "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/"
        f"gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos/"
    )
    response = requests.get(url, timeout=(5, 20))
    if response.status_code == 404:
        return False
    # NOMADS also returns 403 for unpublished cycles. Keep real denials visible.
    if response.status_code == 403:
        page = " ".join(response.text.casefold().split())
        if "<title>request for future data</title>" in page and "this data is not yet available" in page:
            logger.info("NOMADS has not published the %s UTC cycle yet", cycle)
            return False
    response.raise_for_status()
    # Do not match the other grid resolutions, .idx alone, or a default cycle.
    if f"Index of /pub/data/nccf/com/gfs/prod/gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos" not in response.text:
        raise ValueError(f"Unexpected NOMADS directory listing for {cycle}")
    files = set(re.findall(r"""href=["']([^"']+)["']""", response.text))
    for leads in forecast_days(cycle).values():
        for lead in leads:
            name = f"gfs.t{cycle:%H}z.pgrb2.0p25.f{lead:03d}"
            if name not in files or name + ".idx" not in files:
                logger.info("Waiting for %s or its index in %s", name, url)
                return False
    return True


def find_latest_forecast_parameters(now=None):
    """Return midnight UTC and run hour of the newest complete cycle, or None."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    latest = now.replace(
        hour=now.hour // 6 * 6,
        minute=0, second=0, microsecond=0, tzinfo=None,
    )
    for offset in range(0, 24, 6):
        cycle = latest - timedelta(hours=offset)
        if cycle_ready(cycle):
            return cycle.replace(hour=0), cycle.hour
    return None


def find_delta(latest_hour, target_hour):
    """
    Find the delta between the latest hour and the nearest future target hour.
    
    Args:
    latest_hour (int): The current hour (0-23)
    target_hour (int): The target hour (0-23)
    
    Returns:
    int: The number of hours until the next occurrence of the target hour
    """
    if latest_hour <= target_hour:
        return target_hour - latest_hour
    else:
        return (24 - latest_hour) + target_hour
