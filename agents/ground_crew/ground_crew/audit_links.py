"""Read-only pilot for saved site_resources exports. Emit one decision per site and feature."""

import argparse
import asyncio
import json
import logging
from contextlib import closing, nullcontext
from pathlib import Path
from time import time

from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture
from .agent_runner.geography import locate
from .link_history import LinkHistory, RETRY


def action(verdicts):
    if not verdicts:
        return "discover_missing"
    if True in verdicts:
        return "covered"
    if None in verdicts:
        return "retry"
    return "review_stale"


async def check_assignment(row, site, observations, history):
    target = {key: site[key] for key in ("name", "country", "aliases")}
    identity = json.dumps([site["site_id"], target, site["spots"]], sort_keys=True)
    feature = row["feature"]
    locations = row["locations"] = {}
    for url, live in row["checks"].items():
        if not live:
            continue
        state = observations[url, feature]
        key = state["id"]
        prior = history.location(key, identity)
        if prior:
            result, due = prior
        else:
            due = state["due"]
            evidence = history.evidence(key)
            try:
                result = await locate(*evidence, feature, target, site["spots"])
            except Exception as exc:
                logging.exception("Location check failed for %s %s", feature, url)
                result = dict(location="error", error=type(exc).__name__)
                due = min(due, time() + RETRY)
            history.save_location(key, identity, result, due)
        locations[url] = dict(observation=key, **result)
        row["next_check_epoch"] = min(row["next_check_epoch"], due)

    verdicts = {item["location"] for item in locations.values()}
    if "match" in verdicts:
        return
    if "error" in verdicts or any(observations[url, feature]["decision"] == "retry"
                                  for url in row["checks"]):
        row["action"] = "retry"
    elif all(
        item["location"] == "other"
        or (item.get("reason") == "directory" and item.get("baseline") == "other")
        for item in locations.values()
    ):
        # A directory can be worth reviewing while explicitly showing a different
        # place. Never use a conflicting near-coordinate verdict this way.
        row["action"] = "discover_mismatch"
    else:
        row["action"] = "review_location"


async def audit(sites, history=None, *, capture_fn=None, verify_locations=False):
    if verify_locations and history is None:
        raise ValueError("Location checks need persistent history")
    targets = {}
    judges = {"meteostation": MeteostationJudge(), "webcam": WebcamJudge()}
    links = {}
    checks = {}
    for site in sites:
        targets[site["site_id"]] = site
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
            if (prior and prior["due"] > time()
                    and not (verify_locations and prior["live"] and not prior["evidence"])):
                observations[url, feature] = prior
                features[feature] = prior["live"]
            else:
                pending.append(feature)
        if not pending:
            continue
        evidence = None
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
                observations[url, feature] = history.record(
                    url, feature, features[feature], evidence=evidence if verify_locations else None,
                )

    for (site_id, feature), urls in links.items():
        results = {url: checks[url][feature] for url in urls}
        row = dict(site_id=site_id, feature=feature, checks=results, action=action(list(results.values())))
        if history and urls:
            states = [observations[url, feature] for url in urls]
            row["next_check_epoch"] = min(state["due"] for state in states)
            if row["action"] == "review_stale" and any(s["decision"] == "retry" for s in states):
                row["action"] = "retry"
        if verify_locations and row["action"] == "covered":
            await check_assignment(row, targets[site_id], observations, history)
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
