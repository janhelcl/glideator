"""Measure integrated search from site name and country without exposing references."""

import argparse
import asyncio
import json
import sys
from itertools import permutations
from pathlib import Path
from time import monotonic

from .agent_runner import CandidateRetrievalAgent
from .discovery import host
from .eval import cases
from .eval_browser_prompts import STRATEGIES


def overlap(resources, output):
    """Compare only after discovery. A different page can be more useful than the saved one."""
    known_urls = {r["url"] for r in resources}
    found_urls = {r["url"] for r in (output or {}).get("candidate_websites", [])}
    known = {host(url) for url in known_urls} - {""}
    found = {host(url) for url in found_urls} - {""}
    return {
        "matches": sorted(found & known),
        "other": sorted(found - known),
        "missing": sorted(known - found),
        "exact_urls": sorted(url for url in found_urls & known_urls if host(url)),
        "different_pages": sorted(url for url in found_urls - known_urls if host(url) in known),
        "invalid_urls": sorted(url for url in found_urls if not host(url)),
    }


def schedule(ids, strategy):
    orders = list(permutations(STRATEGIES)) if strategy == "all" else [(strategy,)]
    for index, site_id in enumerate(ids):
        for name in orders[index % len(orders)]:
            yield site_id, name


async def run(ids, results=None, *, strategy="control", max_steps=None, timeout=None):
    sites = cases()
    for site_id, name in schedule(ids, strategy):
        agent = CandidateRetrievalAgent("qwen", engines=["browser"])
        agent.n_tries = 1
        agent.browser_prompt = STRATEGIES[name]
        if max_steps is not None:
            agent.run_options["max_steps"] = max_steps
        if timeout is not None:
            agent.run_options["timeout"] = timeout
        print(f"Starting {site_id} {name}", flush=True, file=sys.stderr)
        site = sites[site_id]
        agent.set_task(f"{site['name']} ({site['country']})")
        start = monotonic()
        try:
            result = await agent.run()
            result.update(agent.trace)
        except Exception as exc:
            result = {"is_successful": False, "error": type(exc).__name__}
        result.update(seconds=monotonic() - start, site_id=site_id, strategy=name, limits=agent.run_options)
        result.update(overlap(site["resources"], result.get("structured_output")))
        line = json.dumps(result, ensure_ascii=False)
        print(line, flush=True)
        if results:
            print(line, file=results, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", type=int, nargs="+")
    parser.add_argument("--results", type=Path, help="Write one record per site without browser logs")
    parser.add_argument("--strategy", choices=[*STRATEGIES, "all"], default="control")
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--timeout", type=int, help="Browser Use time budget per attempt in seconds")
    args = parser.parse_args()
    if any(n is not None and n < 1 for n in (args.max_steps, args.timeout)):
        parser.error("Budgets must be positive")
    options = dict(strategy=args.strategy, max_steps=args.max_steps, timeout=args.timeout)
    if args.results:
        with args.results.open("x") as stream:
            asyncio.run(run(args.ids, stream, **options))
    else:
        asyncio.run(run(args.ids, **options))
