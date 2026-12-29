"""Replay all successful captures at native resolution without navigation."""

import asyncio
import json

from .agent_runner.judges import WebcamJudge
from .eval_daylight import ROOT, MANIFEST
from .eval_pipeline import stage


async def replay():
    judge = WebcamJudge()
    judge.preview = (1200, 1800)
    for index, site in enumerate(json.loads(MANIFEST.read_text())):
        for period in (("night", "day") if index % 2 else ("day", "night")):
            path = ROOT / period / str(site["site_id"])
            record = json.loads(path.with_suffix(".json").read_text())
            if "error" in record:
                continue
            snapshot = json.loads(path.with_suffix(".page").read_text())
            image = path.with_suffix(".jpg").read_bytes()

            async def check():
                return {"live": await judge.decide(snapshot, image)}

            await stage(path.with_name(path.name + "-full.json"), check,
                        url=site["url"], captured=record["captured"])


if __name__ == "__main__":
    asyncio.run(replay())
