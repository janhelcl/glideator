"""Run post-discovery stages sequentially from frozen browser results, without DB writes."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from time import monotonic

from .agent_runner import MeteostationExtractorAgent, WebcamExtractorAgent
from .agent_runner.identity import LaunchJudge
from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture
from .discovery import host
from .validation import BrowserValidator, ValidationStatus

FEATURES = {
    "webcam": ("webcams", WebcamExtractorAgent, WebcamJudge),
    "meteostation": ("meteostation", MeteostationExtractorAgent, MeteostationJudge),
}
LIMITS = {"max_steps": 10, "timeout": 120}


def select_runs(sites, paths):
    selected = {}
    for path in paths:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row["strategy"] != "control" or row["site_id"] not in sites:
                continue
            if row["site_id"] in selected or row.get("limits") != LIMITS:
                raise ValueError(f"Duplicate or incompatible discovery for {row['site_id']}")
            selected[row["site_id"]] = row
    if missing := sites.keys() - selected.keys():
        raise ValueError(f"Missing discovery for {sorted(missing)}")
    return selected


async def stage(path, operation, **inputs):
    # Persist failures too. A resume must not silently give failed runs extra attempts.
    if path.exists():
        record = json.loads(path.read_text())
        if record["inputs"] != inputs:
            raise ValueError(f"Different inputs for {path}. Choose a new run directory.")
        return record
    print(path, inputs, flush=True)
    start = monotonic()
    try:
        outcome = await operation()
    except Exception as exc:
        outcome = {"error": type(exc).__name__}
    record = dict(outcome, inputs=inputs, seconds=monotonic() - start)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False))
    tmp.replace(path)
    return record


async def evidence(path, url):
    if not host(url):
        raise ValueError("Invalid web URL")
    snapshot, image = await capture(url)
    path.with_suffix(".jpg").write_bytes(image)
    path.with_suffix(".page").write_text(json.dumps(snapshot, ensure_ascii=False))
    return snapshot, image


async def inspect(path, url, target, judge):
    snapshot, image = await evidence(path, url)
    return {"verdict": await judge.decide(snapshot, image, **target)}


async def extract(feature, url, *, limits=None):
    agent = FEATURES[feature][1]("qwen")
    agent.n_tries = 1
    agent.run_options = (limits or LIMITS).copy()
    agent.set_task(url)
    result = await agent.run()
    output = result.get("structured_output") or {}
    link = output.get(feature + "_url", "").strip() if output.get("found") else ""
    return dict(result, steps=agent.steps, url=link, attempts=agent.attempts)


async def check(path, url, feature):
    snapshot, image = await evidence(path, url)
    return {"live": await FEATURES[feature][2]().decide(snapshot, image)}


async def evaluate_site(folder, site, discovery, validator, judge):
    folder.mkdir(parents=True, exist_ok=True)
    target = {key: site[key] for key in ("name", "country", "aliases")}
    frozen = folder / "discovery.json"
    if frozen.exists():
        if json.loads(frozen.read_text()) != discovery:
            raise ValueError(f"Discovery changed for {folder}")
    else:
        temp = frozen.with_suffix(".tmp")
        temp.write_text(json.dumps(discovery, ensure_ascii=False))
        temp.replace(frozen)
    candidates = (discovery.get("structured_output") or {}).get("candidate_websites", [])
    matches = []
    seen = set()
    for i, candidate in enumerate(candidates):
        url = candidate["url"]
        if not host(url) or url in seen:
            continue
        seen.add(url)

        async def validate():
            return asdict(await validator.validate_url(url))

        result = await stage(folder / f"{i}-validate.json", validate, url=url)
        if result.get("status") not in (ValidationStatus.OK, ValidationStatus.REDIRECTED):
            continue
        path = folder / f"{i}-identity.json"
        identity = await stage(path, lambda: inspect(path, url, target, judge), url=url, **target)
        if identity.get("verdict") == "match":
            matches.append((i, candidate))

    for feature, (flag, _, _) in FEATURES.items():
        ranked = sorted(matches, key=lambda pair: not pair[1]["evidence"][flag])
        for i, candidate in ranked[:2]:
            url = candidate["url"]
            path = folder / f"{i}-{feature}.json"
            result = await stage(path, lambda: extract(feature, url), url=url, **LIMITS)
            link = result.get("url")
            if not link:
                continue
            path = folder / f"{i}-{feature}-judge.json"
            verdict = await stage(path, lambda: check(path, link, feature), url=link)
            if verdict.get("live") is True:
                break
    (folder / "complete").touch()


async def run(manifest, paths, output):
    sites = {s["site_id"]: s for s in json.loads(manifest.read_text())}
    rows = select_runs(sites, paths)
    validator = BrowserValidator(headless=False)
    judge = LaunchJudge()
    try:
        for key, site in sites.items():
            await evaluate_site(output / str(key), site, rows[key], validator, judge)
    finally:
        await validator.close()


async def retry_links(output):
    """Make one independent second visit per negative or errored resource check."""
    for original in sorted(output.glob("*/*-judge.json")):
        prior = json.loads(original.read_text())
        if prior.get("live") is True:
            continue
        feature = original.stem.split("-")[1]
        url = prior["inputs"]["url"]
        path = original.with_name(original.name.replace("-judge", "-retry"))
        await stage(path, lambda: check(path, url, feature), url=url)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("discovery", type=Path, nargs="+")
    parser.add_argument("--retry-links", action="store_true", help="Also recheck negative or failed resource checks once")
    args = parser.parse_args()
    asyncio.run(run(args.manifest, args.discovery, args.output))
    if args.retry_links:
        asyncio.run(retry_links(args.output))
