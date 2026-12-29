"""Search directly for missing resources, then verify each candidate on one page."""

import asyncio
import csv
import json
from pathlib import Path

from .agent_runner.identity import ResourceLocationJudge
from .eval_pipeline import FEATURES, evidence, stage
from .resource_search import LIMITS, candidates, query_for, search

ROOT = Path("outputs/eval/direct")


def gaps():
    # The frozen location replay includes the four manually confirmed retries.
    with open("outputs/resource-locations.csv") as source:
        covered = set()
        for row in csv.DictReader(source):
            if row["run"] == "e2e30" and row["group"] == "original" and row["verdict"] == "match":
                key, capture = row["capture"].split("/")
                covered.add((int(key), capture.split("-")[1]))
    for site in json.loads(Path("outputs/e2e-sites.json").read_text()):
        for feature in FEATURES:
            if (site["site_id"], feature) not in covered:
                yield site, feature


async def evaluate(folder, site, feature, judge, location):
    folder.mkdir(parents=True, exist_ok=True)
    query = query_for(site, feature)
    result = await stage(folder / "search.json", lambda: search(site, feature, query),
                         site=site, feature=feature, query=query, **LIMITS)
    target = {key: site[key] for key in ("name", "country", "aliases")}
    for rank, url in enumerate(candidates(result), 1):
        path = folder / f"{rank}.json"

        async def live():
            return {"live": await judge.decide(*await evidence(path, url))}

        record = await stage(path, live, url=url)
        if record.get("live") is True:
            async def locate():
                snapshot = json.loads(path.with_suffix(".page").read_text())
                image = path.with_suffix(".jpg").read_bytes()
                verdict = await location.decide(snapshot, image, feature=feature, **target)
                return {"verdict": verdict}

            await stage(folder / f"{rank}-location.json", locate, url=url, feature=feature, **target)


async def main():
    location = ResourceLocationJudge()
    for site, feature in gaps():
        folder = ROOT / str(site["site_id"]) / feature
        await evaluate(folder, site, feature, FEATURES[feature][2](), location)


if __name__ == "__main__":
    asyncio.run(main())
