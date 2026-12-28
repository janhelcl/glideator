"""Compare location judgments on reviewed captures against read-only mart spots."""

import csv
import json
from pathlib import Path

from .agent_runner.geography import assess
from .db import get_engine
from .eval_geography import OUTPUT, captures
from .sites import load_spots

FIELDS = (
    "case", "usable", "baseline", "subject", "position", "latitude", "longitude",
    "nearest", "spot_type", "distance_m", "elevation_delta_m", "listed_min_km",
    "location", "reason", "seconds",
)


def labels():
    with open("outputs/direct-results.csv") as source:
        for row in csv.DictReader(source):
            case = f"{row['site_id']}/{row['feature']}/{row['rank']}"
            yield case, (row["location"], row["usable"])
    with open("outputs/e2e-review.csv") as source:
        reviews = {r["attempt"]: r["usable"] for r in csv.DictReader(source)}
    with open("outputs/resource-locations.csv") as source:
        for row in csv.DictReader(source):
            if row["run"] == "e2e30" and row["group"] == "original":
                attempt, visit = row["capture"].rsplit("-", 1)
                # All four positive retries were manually confirmed in eval-e2e.md.
                usable = "yes" if visit == "retry" else reviews[attempt]
                yield "e2e30/" + row["capture"], (row["verdict"], usable)


def evaluate(rows, spots):
    references = dict(labels())
    for case, path, feature, url in rows:
        key = int(case.removeprefix("e2e30/").split("/")[0])
        baseline, usable = references[case]
        page = json.loads(path.with_suffix(".page").read_text())
        record = json.loads((OUTPUT / f"{case}.json").read_text())
        if record["inputs"] != dict(feature=feature, captured=page["time"], url=url):
            raise ValueError(f"Different capture for {case}")
        if record.get("error"):
            raise ValueError(f"Attribution failed for {case}")
        comparison = assess(page["text"], feature, record, spots[key], baseline)
        yield dict(case=case, usable=usable, baseline=baseline,
                   subject=record["subject"], position=record["position"],
                   seconds=round(record["seconds"], 2), **comparison)


if __name__ == "__main__":
    rows = list(captures())
    spots = load_spots(get_engine(), {int(case.removeprefix("e2e30/").split("/")[0]) for case, *_ in rows})
    results = list(evaluate(rows, spots))
    with Path("outputs/geography.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
