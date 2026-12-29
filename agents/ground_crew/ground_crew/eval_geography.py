"""Replay coordinate attribution on frozen positive captures."""

import asyncio
import csv
import json

from .agent_runner.geography import PositionJudge
from .eval_direct import ROOT
from .eval_pipeline import stage

OUTPUT = ROOT.parent / "geography"


def captures():
    with open("outputs/direct-results.csv") as source:
        for row in csv.DictReader(source):
            if "True" in (row["live"], row["full"]):
                case = f"{row['site_id']}/{row['feature']}/{row['rank']}"
                yield case, ROOT / case, row["feature"], row["url"]
    with open("outputs/resource-locations.csv") as source:
        for row in csv.DictReader(source):
            if row["run"] == "e2e30" and row["group"] == "original":
                capture = row["capture"]
                path = ROOT.parent / "e2e30/pages" / capture
                record = json.loads(path.with_suffix(".json").read_text())
                yield f"e2e30/{capture}", path, path.name.split("-")[1], record["inputs"]["url"]


async def replay():
    judge = PositionJudge()
    for case, path, feature, url in captures():
        dest = OUTPUT / f"{case}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        snapshot = json.loads(path.with_suffix(".page").read_text())
        if snapshot["url"] != url:
            raise ValueError(f"Different URL for {case}")
        image = path.with_suffix(".jpg").read_bytes()
        await stage(dest, lambda: judge.decide(snapshot, image, feature=feature),
                    feature=feature, captured=snapshot["time"], url=snapshot["url"])


if __name__ == "__main__":
    asyncio.run(replay())
