"""Tests for ground-crew-backed site resources API."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import crud


@pytest.fixture(autouse=True)
def _clear_site_resources_json_cache():
    crud.invalidate_site_resources_json_cache()
    yield
    crud.invalidate_site_resources_json_cache()


@pytest.mark.asyncio
async def test_get_site_resources_no_extraction_run():
    """When neither preferred nor fallback extraction run exists, return an empty payload."""
    db = AsyncMock()
    empty_result = MagicMock()
    empty_result.mappings.return_value.first.return_value = None
    db.execute = AsyncMock(return_value=empty_result)

    out = await crud.get_site_resources(db, 42)

    assert out.site_id == 42
    assert out.source_run_id is None
    assert out.run_extracted_at is None
    assert out.local_resources == []
    assert out.webcam_urls == []
    assert out.meteostation_urls == []
    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_get_site_resources_from_json_file(monkeypatch, tmp_path):
    """When SITE_RESOURCES_JSON_PATH is set, skip DB and use export JSON."""
    payload = [
        {
            "site_id": 99,
            "source_run_id": 1,
            "run_extracted_at": "2025-01-01T12:00:00",
            "local_resources": [
                {
                    "candidate_id": 10,
                    "name": "Example Club",
                    "url": "https://example.org/",
                    "host": "example.org",
                    "takeoff_landing_areas": True,
                    "rules": False,
                    "fees": None,
                    "access": True,
                    "meteostation": False,
                    "webcams": False,
                }
            ],
            "webcam_url": "https://example.org/cam",
            "webcam_urls": ["https://example.org/cam"],
            "meteostation_url": None,
            "meteostation_urls": [],
        }
    ]
    p = tmp_path / "site_resources.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("SITE_RESOURCES_JSON_PATH", str(p))

    db = AsyncMock()
    out = await crud.get_site_resources(db, 99)
    assert out.site_id == 99
    assert len(out.local_resources) == 1
    assert out.local_resources[0].url == "https://example.org/"
    assert out.webcam_url == "https://example.org/cam"
    db.execute.assert_not_awaited()

    missing = await crud.get_site_resources(db, 100)
    assert missing.local_resources == []
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_validated_candidates_include_camera_and_station_urls():
    run = MagicMock()
    run.mappings.return_value.first.return_value = {"run_id": 17, "extracted_at": None}

    def rows(*values):
        result = MagicMock()
        result.mappings.return_value.all.return_value = values
        return result

    db = AsyncMock()
    camera = {"webcam_url": "https://example.org/cam"}
    station = {"meteostation_url": "https://example.org/station"}
    db.execute.side_effect = [
        run,
        rows({"candidate_id": 5, "url": "https://example.org"}),
        rows(camera, camera),
        rows(station, station),
    ]

    resources = await crud.get_site_resources(db, 42)

    assert resources.webcam_urls == [resources.webcam_url] == [camera["webcam_url"]]
    assert resources.meteostation_urls == [resources.meteostation_url] == [station["meteostation_url"]]
    statement, params = db.execute.await_args.args
    assert "meteostation_extractions" in str(statement)
    assert params == {"cids": [5]}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("site_id", "station", "expected"),
    [
        (21, "https://pgsonda.cz/kozakov/", None),
        (3, "https://pgsonda.cz/kozakov/", "https://pgsonda.cz/kozakov/"),
        (5, "https://www.windguru.cz/station/1144", "https://www.windguru.cz/station/2277"),
        (12, "https://www.windguru.cz/station/1144", "https://www.windguru.cz/station/1143"),
        (23, "https://www.windguru.cz/station/1144", "https://www.windguru.cz/station/2679"),
        (21, "https://vetromerka.cz/", "https://vetromerka.cz/"),
        (30, "https://www.windguru.cz/station/1144", "https://www.windguru.cz/station/1144"),
    ],
)
async def test_station_corrections_survive_export(monkeypatch, tmp_path, site_id, station, expected):
    p = tmp_path / "site_resources.json"
    p.write_text(json.dumps([{
        "site_id": site_id,
        "meteostation_url": station,
        "meteostation_urls": [station],
        "webcam_url": "https://example.org/cam",
    }]), encoding="utf-8")
    monkeypatch.setenv("SITE_RESOURCES_JSON_PATH", str(p))

    db = AsyncMock()
    result = await crud.get_site_resources(db, site_id)

    assert result.meteostation_url == expected
    assert result.meteostation_urls == ([expected] if expected else [])
    assert result.webcam_url == "https://example.org/cam"
    db.execute.assert_not_awaited()
