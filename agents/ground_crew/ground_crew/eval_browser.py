"""Measure integrated search from site name and country without exposing references."""

import argparse
import asyncio
import json
from pathlib import Path
from time import monotonic

from .agent_runner import CandidateRetrievalAgent
from .discovery import host
from .eval import cases


async def run(ids, results=None):
    sites = cases()
    agent = CandidateRetrievalAgent("qwen", engines=["browser"])
    agent.n_tries = 1
    for site_id in ids:
        site = sites[site_id]
        agent.set_task(f"{site['name']} ({site['country']})")
        start = monotonic()
        try:
            result = await agent.run()
            result.update(agent.trace)
        except Exception as exc:
            result = {"is_successful": False, "error": type(exc).__name__}
        result.update(seconds=monotonic() - start, site_id=site_id)
        known = {host(r["url"]) for r in site["resources"]}
        output = result.get("structured_output") or {}
        found = {host(r["url"]) for r in output.get("candidate_websites", [])}
        result.update(matches=sorted(found & known), other=sorted(found - known),
                      missing=sorted(known - found))
        line = json.dumps(result, ensure_ascii=False)
        print(line, flush=True)
        if results:
            print(line, file=results, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", type=int, nargs="+")
    parser.add_argument("--results", type=Path, help="Write one record per site without browser logs")
    args = parser.parse_args()
    if args.results:
        with args.results.open("x") as stream:
            asyncio.run(run(args.ids, stream))
    else:
        asyncio.run(run(args.ids))
