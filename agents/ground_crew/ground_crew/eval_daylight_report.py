"""Combine independent manual webcam labels with the two checkpoint sets."""

import csv
import json
from pathlib import Path

from .eval_daylight import ROOT, MANIFEST


def read(path):
    return json.loads(path.read_text())


def score(folder, site, labels):
    key = site["site_id"]
    capture = read(folder / f"{key}.json")
    if capture["inputs"]["url"] != site["url"]:
        raise ValueError(f"Different URL for {key}")
    row = dict(site_id=key, name=site["name"], period=folder.name, captured=capture.get("captured", ""),
               error=capture.get("error", ""), expected="", relevant="", live="", baseline="",
               location="", reason="", evidence="", seconds=round(capture["seconds"], 2),
               full="", full_error="", full_seconds="")
    if row["error"]:
        return row
    label = labels[folder.name, key]
    if label["captured"] != row["captured"]:
        raise ValueError(f"Different capture for {key}")
    for field in ("expected", "relevant", "evidence"):
        row[field] = label[field]
    for suffix in ("full", "live", "location"):
        stage = read(folder / f"{key}-{suffix}.json")
        if stage["inputs"]["captured"] != row["captured"] or stage["inputs"]["url"] != site["url"]:
            raise ValueError(f"Different {suffix} input for {key}")
        if suffix == "full":
            row["full"] = stage.get("live", "")
            row["full_error"] = stage.get("error", "")
            row["full_seconds"] = round(stage["seconds"], 2)
            continue
        row["seconds"] = round(row["seconds"] + stage["seconds"], 2)
        for field in ("live", "baseline", "location", "reason", "error"):
            if field in stage:
                row[field] = stage[field]
        if row["live"] is not True:
            break
    return row


if __name__ == "__main__":
    with open("outputs/daylight-review.csv") as source:
        labels = {(r["period"], int(r["site_id"])): r for r in csv.DictReader(source)}
    rows = [score(ROOT / period, site, labels)
            for site in read(MANIFEST) for period in ("night", "day")]
    with Path("outputs/daylight-results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
