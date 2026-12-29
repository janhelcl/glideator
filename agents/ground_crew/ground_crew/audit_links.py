"""Read-only pilot for saved site_resources exports. Emit one decision per site and feature."""

import argparse
import asyncio
import json
import logging
from contextlib import closing, nullcontext
from pathlib import Path
from time import time

from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture
from .link_history import LinkHistory


def action(verdicts):
    if not verdicts:
        return "discover_missing"
    if True in verdicts:
        return "covered"
    if None in verdicts:
        return "retry"
    return "review_stale"


async def audit(sites, history=None, *, capture_fn=None):
    judges = {"meteostation": MeteostationJudge(), "webcam": WebcamJudge()}
    links = {}
    checks = {}
    for site in sites:
        for feature in judges:
            urls = site.get(f"{feature}_urls") or [site.get(f"{feature}_url")]
            links[site["site_id"], feature] = list(dict.fromkeys(filter(None, urls)))
            for url in links[site["site_id"], feature]:
                checks.setdefault(url, {})[feature] = None

    observations = {}
    for url, features in checks.items():
        pending = []
        for feature in features:
            prior = history and history.latest(url, feature)
            if prior and prior["due"] > time():
                observations[url, feature] = prior
                features[feature] = prior["live"]
            else:
                pending.append(feature)
        if not pending:
            continue
        try:
            evidence = await (capture_fn or capture)(url)
        except Exception:
            logging.exception("Capture failed for %s", url)
        else:
            for feature in pending:
                try:
                    features[feature] = await judges[feature].decide(*evidence)
                except Exception:
                    logging.exception("Judge failed for %s %s", feature, url)
        if history:
            for feature in pending:
                observations[url, feature] = history.record(url, feature, features[feature])

    for (site_id, feature), urls in links.items():
        results = {url: checks[url][feature] for url in urls}
        row = dict(site_id=site_id, feature=feature, checks=results, action=action(list(results.values())))
        if history and urls:
            states = [observations[url, feature] for url in urls]
            row["next_check_epoch"] = min(state["due"] for state in states)
            if row["action"] == "review_stale" and any(s["decision"] == "retry" for s in states):
                row["action"] = "retry"
        yield row


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--sites", type=int, nargs="+")
    parser.add_argument("--history", type=Path, help="Local SQLite history. Recheck only due links.")
    args = parser.parse_args()
    sites = json.loads(args.export.read_text())
    selected = (s for s in sites if not args.sites or s["site_id"] in args.sites)
    with closing(LinkHistory(args.history)) if args.history else nullcontext() as history:
        async for row in audit(selected, history):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
