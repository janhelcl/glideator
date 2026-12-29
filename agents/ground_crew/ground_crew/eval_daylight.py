"""Paired single-link webcam checks on a fixed sample of saved links."""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .agent_runner.geography import PositionJudge, assess
from .agent_runner.identity import ResourceLocationJudge
from .agent_runner.judges import WebcamJudge
from .db import get_engine
from .eval_pipeline import evidence, stage
from .sites import load_spots

ROOT = Path("outputs/eval/daylight")
MANIFEST = Path("outputs/daylight-sites.json")
ZONE = ZoneInfo("Europe/Berlin")


def in_window(period, when):
    hour = when.astimezone(ZONE).hour
    return 10 <= hour < 15 if period == "day" else hour >= 20 or hour < 5


async def run(period):
    sites = json.loads(MANIFEST.read_text())
    spots = load_spots(get_engine(), {s["site_id"] for s in sites})
    judge, identity, geo = WebcamJudge(), ResourceLocationJudge(), PositionJudge()
    folder = ROOT / period
    folder.mkdir(parents=True, exist_ok=True)
    for site in sites:
        key, url = site["site_id"], site["url"]
        path = folder / f"{key}.json"
        if not path.exists() and not in_window(period, datetime.now(ZONE)):
            raise ValueError(f"Outside the {period} capture window")

        async def grab():
            snapshot, _ = await evidence(path, url)
            return {"captured": snapshot["time"]}

        record = await stage(path, grab, url=url)
        if "error" in record:
            continue
        if not in_window(period, datetime.fromisoformat(record["captured"])):
            raise ValueError(f"Wrong period for {path}")
        page = json.loads(path.with_suffix(".page").read_text())
        image = path.with_suffix(".jpg").read_bytes()
        inputs = dict(url=url, captured=record["captured"])

        async def check():
            return {"live": await judge.decide(page, image)}

        live = await stage(folder / f"{key}-live.json", check, **inputs)
        if live.get("live") is not True:
            continue
        target = {k: site[k] for k in ("name", "country", "aliases")}

        async def locate():
            verdict = await identity.decide(page, image, feature="webcam", **target)
            attribution = await geo.decide(page, image, feature="webcam")
            result = assess(page["text"], "webcam", attribution, spots[key], verdict)
            return dict(baseline=verdict, subject=attribution["subject"], **result)

        await stage(folder / f"{key}-location.json", locate, **inputs, **target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", choices=("day", "night"))
    asyncio.run(run(parser.parse_args().period))
