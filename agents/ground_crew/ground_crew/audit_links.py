"""Read-only pilot for saved site_resources exports. Emit one decision per site and feature."""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture


def action(verdicts):
    if not verdicts:
        return "discover_missing"
    if True in verdicts:
        return "covered"
    if None in verdicts:
        return "retry"
    return "review_stale"


async def audit(sites):
    judges = {"meteostation": MeteostationJudge(), "webcam": WebcamJudge()}
    links = {}
    checks = {}
    for site in sites:
        for feature in judges:
            urls = site.get(f"{feature}_urls") or [site.get(f"{feature}_url")]
            links[site["site_id"], feature] = list(dict.fromkeys(filter(None, urls)))
            for url in links[site["site_id"], feature]:
                checks.setdefault(url, {})[feature] = None

    for url, features in checks.items():
        try:
            evidence = await capture(url)
        except Exception:
            logging.exception("Capture failed for %s", url)
            continue
        for feature in features:
            try:
                features[feature] = await judges[feature].decide(*evidence)
            except Exception:
                logging.exception("Judge failed for %s %s", feature, url)

    for (site_id, feature), urls in links.items():
        results = {url: checks[url][feature] for url in urls}
        yield dict(site_id=site_id, feature=feature, checks=results, action=action(list(results.values())))


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--sites", type=int, nargs="+")
    args = parser.parse_args()
    sites = json.loads(args.export.read_text())
    async for row in audit(s for s in sites if not args.sites or s["site_id"] in args.sites):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
