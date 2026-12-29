"""Replay named launch checks on single-page captures without repeating navigation."""

import argparse
import asyncio
import csv
import json
from pathlib import Path
from time import monotonic

from .agent_runner.identity import LaunchJudge, mentions
from .eval_judges import collect, read_capture


async def evaluate(folder, cases, stream):
    labels = json.loads((folder / "labels.json").read_text())
    captures = {label["url"]: (key, label) for key, label in labels.items()}
    judge = LaunchJudge()
    writer = csv.DictWriter(stream, [
        "group", "name", "country", "aliases", "url", "expected", "mentioned",
        "verdict", "seconds", "error",
    ], lineterminator="\n")
    writer.writeheader()
    for case in cases:
        key, label = captures[case["url"]]
        row = dict(case)
        if "error" in label:
            row["error"] = "capture/" + label["error"]
        else:
            snapshot, image = read_capture(folder, key, label)
            aliases = list(filter(None, case["aliases"].split("|")))
            row["mentioned"] = bool(mentions(snapshot["text"], [case["name"], *aliases]))
            start = monotonic()
            try:
                row["verdict"] = await judge.decide(
                    snapshot, image, name=case["name"], country=case["country"], aliases=aliases
                )
            except Exception as exc:
                row["error"] = "inference/" + type(exc).__name__
            row["seconds"] = round(monotonic() - start, 2)
        writer.writerow(row)
        stream.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--capture", action="store_true", help="Collect once per URL into a new folder first")
    args = parser.parse_args()
    with args.cases.open(newline="") as source:
        cases = list(csv.DictReader(source))
    if args.results.exists():
        parser.error("Choose a new results filename")
    if args.capture:
        asyncio.run(collect(args.folder, [case["url"] for case in cases]))
    with args.results.open("x", newline="") as stream:
        asyncio.run(evaluate(args.folder, cases, stream))
