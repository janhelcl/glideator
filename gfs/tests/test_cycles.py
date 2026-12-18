from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
import requests

from gfs import utils


NOW = datetime(2026, 12, 13, 4, tzinfo=timezone.utc)
MIDNIGHT = datetime(2026, 12, 13)


def listing(cycle):
    path = f"/pub/data/nccf/com/gfs/prod/gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos"
    names = [
        f'gfs.t{cycle:%H}z.pgrb2.0p25.f{hour:03d}{suffix}'
        for leads in utils.forecast_days(cycle).values()
        for hour in leads
        for suffix in ("", ".idx")
    ]
    return Mock(status_code=200, text=f"<title>Index of {path}</title>" + "".join(
        f'<a href="{name}">{name}</a>' for name in names
    ))


@pytest.mark.parametrize("hour, first", [(0, 9), (6, 3), (12, 21), (18, 15)])
def test_utc_leads(hour, first):
    cycle = MIDNIGHT.replace(hour=hour)
    days = utils.forecast_days(cycle)
    assert len(days) == 7
    for i, (day, leads) in enumerate(days.items()):
        assert day == (MIDNIGHT + timedelta(days=i + int(hour >= 12))).date()
        assert leads == [first + 24 * i + offset for offset in (0, 3, 6)]


@pytest.mark.parametrize("missing", ["f009", "f159.idx", "f081"])
def test_partial_cycle_uses_complete_previous_day(monkeypatch, missing):
    partial = listing(MIDNIGHT)
    partial.text = partial.text.replace(f'0p25.{missing}"', '0p50.other"')
    previous = MIDNIGHT - timedelta(hours=6)
    get = Mock(side_effect=[partial, listing(previous)])
    monkeypatch.setattr(utils.requests, "get", get)
    assert utils.find_latest_forecast_parameters(NOW) == (previous.replace(hour=0), 18)
    assert get.call_args.args[0].endswith("gfs.20261212/18/atmos/")
    assert get.call_args.kwargs["timeout"]


def test_midnight_is_valid(monkeypatch):
    monkeypatch.setattr(utils.requests, "get", Mock(return_value=listing(MIDNIGHT)))
    assert utils.find_latest_forecast_parameters(NOW) == (MIDNIGHT, 0)


def test_no_cycle_and_unexpected_failures(monkeypatch):
    get = Mock(return_value=Mock(status_code=404))
    monkeypatch.setattr(utils.requests, "get", get)
    assert utils.find_latest_forecast_parameters(NOW) is None
    assert get.call_count == 4
    get.return_value = listing(MIDNIGHT - timedelta(hours=6))
    with pytest.raises(ValueError, match="Unexpected NOMADS"):
        utils.find_latest_forecast_parameters(NOW)
    get.side_effect = requests.Timeout()
    with pytest.raises(requests.Timeout):
        utils.find_latest_forecast_parameters(NOW)


def forbidden(body):
    response = requests.Response()
    response.status_code = 403
    response._content = body.encode()
    return response


def test_future_data_uses_previous_complete_cycle(monkeypatch):
    pending = forbidden(
        "<title>Request for Future Data</title><p>This data is not yet available. </p>"
    )
    get = Mock(side_effect=[pending, listing(MIDNIGHT.replace(hour=12))])
    monkeypatch.setattr(utils.requests, "get", get)
    assert utils.find_latest_forecast_parameters(NOW.replace(hour=18)) == (MIDNIGHT, 12)
    assert get.call_count == 2


@pytest.mark.parametrize("body", [
    "<title>Access denied</title>",
    "<title>Request for Future Data</title>",
    "This data is not yet available.",
])
def test_other_forbidden_responses_fail_immediately(monkeypatch, body):
    get = Mock(return_value=forbidden(body))
    monkeypatch.setattr(utils.requests, "get", get)
    with pytest.raises(requests.HTTPError, match="403"):
        utils.find_latest_forecast_parameters(NOW)
    get.assert_called_once()
