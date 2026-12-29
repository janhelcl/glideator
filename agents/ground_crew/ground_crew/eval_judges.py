"""Capture once, label independently, then score both judges on identical evidence."""

import argparse
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic

from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture
from .judge_metrics import score

JUDGES = {"meteostation": MeteostationJudge, "webcam": WebcamJudge}


async def collect(folder, urls):
    folder.mkdir(parents=True, exist_ok=False)
    labels = {}
    for i, url in enumerate(dict.fromkeys(urls)):
        key = str(i)
        print(key, url, flush=True)
        start = monotonic()
        try:
            page, image = await capture(url)
        except Exception as exc:
            print(url, type(exc).__name__, str(exc).split("\n", 1)[0])
            labels[key] = {"url": url, "error": type(exc).__name__, "seconds": monotonic() - start}
        else:
            labels[key] = {"url": url, "seconds": monotonic() - start, **dict.fromkeys(JUDGES)}
            (folder / f"{key}.json").write_text(json.dumps(page, ensure_ascii=False))
            (folder / f"{key}.jpg").write_bytes(image)
        # Keep completed captures usable if a later site stalls or the run is stopped.
        temp = folder / "labels.tmp"
        temp.write_text(json.dumps(labels, indent=2))
        temp.replace(folder / "labels.json")


def read_capture(folder, key, label):
    snapshot = json.loads((folder / f"{key}.json").read_text())
    if snapshot["url"] != label["url"]:
        raise ValueError(f"Snapshot {key} does not match labels")
    return snapshot, (folder / f"{key}.jpg").read_bytes()


async def decide(judge, snapshot, image, expected):
    start = monotonic()
    try:
        actual = await judge.decide(snapshot, image)
    except Exception as exc:
        print(snapshot["url"], type(exc).__name__)
        actual = None
    return dict(expected=expected, actual=actual, seconds=monotonic() - start)


async def evaluate(folder, features=None, clock_test=None):
    labels = json.loads((folder / "labels.json").read_text())
    results = []
    for feature in features or JUDGES:
        judge = JUDGES[feature]()
        rows = []
        pairs = []
        for key in dict.fromkeys(clock_test or labels):
            label = labels[key]
            expected = label.get(feature)
            if clock_test and expected is not True:
                raise ValueError(f"Clock test requires a labeled positive for {feature} at {key}")
            if expected is None:
                continue
            snapshot, image = read_capture(folder, key, label)
            row = await decide(judge, snapshot, image, expected)
            print(feature, key, row, flush=True)
            rows.append(row)
            results.append(dict(feature=feature, key=key, url=label["url"], hours=0, **row))
            if clock_test:
                # Use only on resources with absolute dates, never relative ages.
                later = datetime.fromisoformat(snapshot["time"]) + timedelta(days=1)
                aged = dict(snapshot, time=later.isoformat(timespec="minutes"))
                stale = await decide(judge, aged, image, False)
                pairs.append(row["actual"] is True and stale["actual"] is False)
                results.append(dict(feature=feature, key=key, url=label["url"], hours=24, **stale))
                print(feature, key, "+24h", stale, flush=True)
        if clock_test:
            print(feature, "correct pairs", sum(pairs), "of", len(pairs))
        else:
            print(feature, score(rows), "unscored", len(labels) - len(rows))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", nargs="+", metavar="URL")
    mode.add_argument("--feature", action="append", choices=JUDGES)
    parser.add_argument("--clock-test", nargs="+", metavar="KEY",
                        help="Replay dated positives at capture time and 24 hours later")
    parser.add_argument("--results", type=Path, help="Write individual decisions as JSON")
    args = parser.parse_args()
    if args.clock_test and len(args.feature or []) != 1:
        parser.error("--clock-test requires exactly one --feature")
    if args.capture:
        if args.results:
            parser.error("--results is for scoring only")
        asyncio.run(collect(args.folder, args.capture))
    else:
        if args.results and args.results.exists():
            parser.error("Choose a new results file")
        results = asyncio.run(evaluate(args.folder, args.feature, args.clock_test))
        if args.results:
            args.results.write_text(json.dumps(results, indent=2))
