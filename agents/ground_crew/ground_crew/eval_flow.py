"""Run paired live browser evaluations from frozen candidate and feature inputs."""

import argparse
import asyncio
import json
import random
import sys
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from dotenv import load_dotenv

from .agent_runner import agents
from .discovery import host
from .eval import OUTPUTS, cases, save

MODELS = ("qwen", "openai:gpt-6-luna")
FEATURES = ("webcam", "meteostation")
SEED = 8804
STEPS = 16
TIMEOUT = {"investigation": 160, "webcam": 110, "meteostation": 110}


def prepare(source, folder):
    config = json.loads((source / "config.json").read_text())
    sites = cases()
    rng = random.Random(SEED)
    by_country = {}
    for site_id in sorted(set(config["ids"]) - {73, 195}):
        country = sites[site_id]["country"]
        by_country.setdefault(country, []).append(site_id)
    tasks = []
    for country, choices in sorted(by_country.items()):
        site_id = rng.choice(choices)
        row = json.loads((source / f"jina-pair-{site_id}.json").read_text())
        picks = row["runs"][MODELS[1]]["picks"]
        tasks.append(
            {
                "key": f"investigation-{site_id}",
                "stage": "investigation",
                "site_id": site_id,
                "name": row["name"],
                "country": country,
                "references": row["reference_urls"],
                "picks": picks,
                "search": {"hits": row["hits"], "attempts": row["attempts"]},
            }
        )

    used_sites = {73, 195, *(task["site_id"] for task in tasks)}
    used_hosts = set()
    for feature in FEATURES:
        by_country = {}
        for file in sorted(OUTPUTS.glob(f"{feature}_results*.jsonl")):
            for line in file.read_text().splitlines():
                row = json.loads(line)
                i = row["site_id"]
                url = row.get(f"{feature}_url")
                if i not in sites or i in used_sites or not row.get("found") or not host(url or ""):
                    continue
                country = sites[i]["country"]
                pool = by_country.setdefault(country, {})
                key = (i, row["url"])
                pool.setdefault(key, set()).add(url)
        countries = sorted(by_country)
        rng.shuffle(countries)
        count = 0
        for country in countries:
            pool = by_country[country]
            keys = sorted(k for k in pool if k[0] not in used_sites and host(k[1]) not in used_hosts)
            if not keys:
                continue
            i, url = rng.choice(keys)
            used_sites.add(i)
            used_hosts.add(host(url))
            tasks.append(
                {
                    "key": f"{feature}-{i}",
                    "stage": feature,
                    "site_id": i,
                    "name": sites[i]["name"],
                    "country": country,
                    "source_url": url,
                    "references": sorted(pool[i, url]),
                }
            )
            count += 1
            if count == 5:
                break
        if count < 5:
            raise ValueError(f"Only {count} eligible {feature} countries")
    folder.mkdir(parents=True, exist_ok=True)
    save(
        folder / "manifest.json",
        {"models": list(MODELS), "seed": SEED, "max_steps": STEPS, "timeouts": TIMEOUT, "tasks": tasks},
    )


async def execute(task, model, manifest):
    load_dotenv()
    stage = task["stage"]
    agent_type = {
        "investigation": agents.CandidateRetrievalAgent,
        "webcam": agents.WebcamExtractorAgent,
        "meteostation": agents.MeteostationExtractorAgent,
    }[stage]
    runner = agent_type(model)
    runner.n_tries = 1

    unlimited = manifest.get("unlimited", False)

    class EvaluationAgent(agents.Agent):
        async def run(self):
            if unlimited:
                # Browser Use 1.0 requires positive numeric limits. Infinity would
                # produce NaN in its delivery calculation, so use unreachable caps.
                history = await super().run(max_steps=sys.maxsize - 1, timeout=1_000_000_000)
            else:
                history = await super().run(
                    max_steps=manifest["max_steps"], timeout=manifest["timeouts"][stage]
                )
            print(f"Browser result {history.status}, success={history.is_successful()}", flush=True)
            return history

    browser_factory = agents.Browser

    def browser(*args, **kwargs):
        kwargs["headless"] = manifest.get("headless", True)
        return browser_factory(*args, **kwargs)

    with patch.object(agents, "Agent", EvaluationAgent), patch.object(agents, "Browser", browser):
        if stage == "investigation":
            runner.set_task(f"{task['name']} ({task['country']})")
            with (
                patch.object(agents, "select", return_value={"picks": task["picks"]}),
                patch.object(agents, "add_shortlist_usage"),
            ):
                if not task["picks"]:
                    return {"is_successful": True, "structured_output": {"candidate_websites": []}}
                return await runner.run(search=task["search"])
        runner.set_task(task["source_url"])
        return await runner.run()


def outputs(folder, task, model):
    return folder / f"{task['key']}-{model.replace(':', '_')}.json"


async def worker(folder, manifest, task, model):
    started = monotonic()
    try:
        result = await execute(task, model, manifest)
    except Exception as exc:  # noqa: BLE001 - individual task failures remain in the denominator
        result = {"is_successful": False, "error": type(exc).__name__}
    save(outputs(folder, task, model), {"seconds": monotonic() - started, **result})


async def run(folder, manifest, jobs):
    async def one(task, model, slots):
        path = outputs(folder, task, model)
        if path.exists():
            return
        async with slots:
            with path.with_suffix(".log").open("w") as log:
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-u",
                    "-m",
                    "ground_crew.eval_flow",
                    str(folder),
                    "--worker",
                    task["key"],
                    model,
                    stdout=log,
                    stderr=asyncio.subprocess.STDOUT,
                    start_new_session=True,
                )
                started = monotonic()
                timed_out = False
                if manifest.get("unlimited", False):
                    await process.wait()
                else:
                    try:
                        await asyncio.wait_for(
                            process.wait(), timeout=manifest["timeouts"][task["stage"]] + 45
                        )
                    except TimeoutError:
                        import os
                        import signal

                        timed_out = True
                        os.killpg(process.pid, signal.SIGTERM)
                        await process.wait()
                if not path.exists():
                    save(
                        path,
                        {
                            "is_successful": False,
                            "error": "worker_timeout" if timed_out else "worker_exit",
                            "seconds": monotonic() - started,
                        },
                    )
            result = json.loads(path.read_text())
            print(task["key"], model, result["is_successful"], round(result["seconds"]), flush=True)

    slots = {m: asyncio.Semaphore(jobs) for m in manifest["models"]}
    queue = [
        one(task, model, slots[model]) for task in manifest["tasks"] for model in manifest["models"]
    ]
    await asyncio.gather(*queue)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--prepare", type=Path, metavar="SAVED_SEARCH_FOLDER")
    parser.add_argument("--jobs", type=int, default=3, help="Concurrency per model")
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    path = args.folder / "manifest.json"
    if args.prepare:
        if path.exists():
            parser.error("Use a new folder to prepare a manifest")
        prepare(args.prepare, args.folder)
        return
    manifest = json.loads(path.read_text())
    if args.worker:
        key, model = args.worker
        task = next(t for t in manifest["tasks"] if t["key"] == key)
        asyncio.run(worker(args.folder, manifest, task, model))
    else:
        if args.jobs < 1:
            parser.error("--jobs must be positive")
        asyncio.run(run(args.folder, manifest, args.jobs))


if __name__ == "__main__":
    main()
