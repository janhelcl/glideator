"""Paired candidate discovery benchmark. No production DB reads or writes."""

import argparse
import asyncio
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.async_api import Error as BrowserError
from pydantic_ai.exceptions import AgentRunError, UserError

from . import browser_search, eval_search, jina
from .agent_runner.models import resolve_model
from .agent_runner.shortlist import INSTRUCTIONS, select
from .discovery import Discovery, require_results
from .eval_scoring import host, report, score
from .queries import queries

OUTPUTS = Path(__file__).resolve().parents[1] / "outputs"
DEFAULT_IDS = [
    34,
    82,
    1,
    68,
    223,
    185,
    242,
    133,
    76,
    239,
    251,
    182,
    24,
    35,
    83,
    10,
    69,
    225,
    186,
    243,
    134,
    77,
    240,
    252,
    183,
    25,
]


def cases():
    with (OUTPUTS / "candidate_retrieval_results_full.jsonl").open() as f:
        names = {row["site_id"]: row for row in map(json.loads, f)}
    sites = {
        i: {
            "site_id": i,
            "name": names[i]["site_name"],
            "country": names[i]["country"],
            "resources": row["local_resources"],
        }
        for row in json.loads((OUTPUTS / "site_resources.json").read_text())
        if (i := row["site_id"]) in names and row["local_resources"]
    }

    for i, name, operator, url in [
        (251, "Bunloc", "Come Fly", "https://comefly.ro/zbor-parapanta-brasov/"),
        (252, "Clopotiva", "Club Aeron", "https://clubaeron.ro/ro/despre-noi"),
    ]:
        sites[i] = {
            "site_id": i,
            "name": name,
            "country": "RO",
            "resources": [{"url": url, "name": operator}],
        }
    return sites


def error_label(exc):
    # Avoid logging API headers or full provider error bodies.
    code = getattr(exc, "status_code", None)
    if match := re.search(r"HTTP (\d{3})", str(exc)):
        code = match[1]
    return type(exc).__name__ + (f" HTTP {code}" if code else "")


async def collect(source, case, sites, query):
    if source == "archive":
        return eval_search.archive(case, sites.values()), 0.0
    return await browser_search.search(source, query)


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


async def run(folder, ids, sources, models, search_only=False, *, replay=False):
    load_dotenv()
    if replay and search_only:
        raise ValueError("Choose search or replay")
    if search_only:
        models = []
    for values in (ids, sources) if search_only else (ids, sources, models):
        if not values or len(set(values)) != len(values):
            raise ValueError("Supply unique, nonempty lists of sites, sources and models")
    sites = cases()
    if any(i not in sites for i in ids):
        raise ValueError("Choose site IDs with reference resources")
    folder.mkdir(parents=True, exist_ok=True)
    config = {
        "ids": ids,
        "sources": sources,
        "models": models,
        "instructions": INSTRUCTIONS,
        "queries": {str(i): queries(sites[i]["name"], sites[i]["country"]) for i in ids},
        "model_names": [resolve_model(m)[0].model for m in models],
    }
    config_path = folder / "config.json"
    if config_path.exists():
        previous = json.loads(config_path.read_text())
        if any(previous[k] != config[k] for k in ("ids", "sources", "queries")):
            raise ValueError("Search settings changed. Choose another output directory.")
        if previous["models"] and previous["instructions"] != INSTRUCTIONS:
            raise ValueError("Shortlist instructions changed. Choose another output directory.")
        names = dict(zip(previous["models"], previous["model_names"], strict=True))
        for model, name in zip(models, config["model_names"], strict=True):
            if names.setdefault(model, name) != name:
                raise ValueError(f"Model identity changed for {model}")
        config.update(models=list(names), model_names=list(names.values()))
    elif replay:
        raise ValueError("Missing saved search configuration")
    if replay:
        for source in sources:
            for i in ids:
                path = folder / f"{source}-{i}.json"
                if not path.exists() or "hits" not in json.loads(path.read_text()):
                    raise ValueError(f"Missing completed search in {path}")
    save(config_path, config)
    rows = []
    blocked = {}
    discoveries = {"combined": Discovery(browser_search.ENGINES), "jina-pair": Discovery(["jina-pair"])}
    for source in sources:
        for i in ids:
            case = sites[i]
            path = folder / f"{source}-{i}.json"
            terms = config["queries"][str(i)]
            query = terms[:2] if source == "jina-pair" else terms if source == "combined" else terms[0]
            row = {
                "source": source,
                "site_id": i,
                "name": case["name"],
                "country": case["country"],
                "reference_urls": [r["url"] for r in case["resources"]],
                "query": None if source == "archive" else query,
                "runs": {},
            }
            if path.exists():
                cached = json.loads(path.read_text())
                if any(cached[key] != value for key, value in row.items() if key != "runs"):
                    raise ValueError(
                        f"Case changed since {path} was saved. Use a fresh output directory."
                    )
                row = cached
            rows.append(row)
            if "hits" not in row:
                if replay:
                    raise ValueError(f"Missing completed search in {path}")
                if source in blocked:
                    row["error"] = "Skipped after " + blocked[source]
                    save(path, row)
                    continue
                try:
                    if source == "jina":
                        hits, row["search_tokens"] = await jina.search(query, case["country"])
                        cost = None
                    elif source in discoveries:
                        data = await discoveries[source].discover(case)
                        row["attempts"] = data["attempts"]
                        cost = 0.0
                        if source == "jina-pair":
                            tokens = [a.get("search_tokens") for a in data["attempts"]]
                            row["search_tokens"] = None if None in tokens else sum(tokens)
                            cost = None
                        hits = require_results(data)
                    else:
                        hits, cost = await collect(source, case, sites, query)
                    if any(not host(hit["url"]) for hit in hits):
                        raise ValueError("Invalid search URL")
                    row.update(hits=hits, search_cost_usd=cost, collected=datetime.now(UTC).isoformat())
                    row.pop("error", None)
                except (BrowserError, OSError, RuntimeError, ValueError, KeyError) as exc:
                    row["error"] = error_label(exc)
                    if isinstance(exc, (PermissionError, KeyError)) or re.search(
                        "HTTP (401|402|403|429)", row["error"]
                    ):
                        blocked[source] = row["error"]
                save(path, row)
            if "error" in row:
                print(source, i, row["error"], flush=True)
                continue
            if search_only:
                print(source, i, len(row["hits"]), flush=True)
                continue
            urls = [hit["url"] for hit in row["hits"]]
            for model in models:
                if "score" in row["runs"].get(model, {}):
                    continue
                try:
                    result = (
                        await select(model, case, row["hits"])
                        if urls
                        else {
                            "picks": [],
                            "seconds": 0,
                            "tokens": 0,
                            "cost_usd": 0,
                        }
                    )
                    result["score"] = score(row["reference_urls"], urls, result["picks"])
                except (AgentRunError, UserError, OSError, RuntimeError, ValueError) as exc:
                    result = {"error": error_label(exc)}
                row["runs"][model] = result
                save(path, row)
                print(source, i, model, result.get("error", result.get("picks")), flush=True)
    write_report(folder, rows, sources, config["models"])
    return rows


def write_report(folder, rows, sources, models):
    summary = report(rows, sources, models)
    (folder / "report.md").write_text(summary)
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--sites", type=int, nargs="+", default=None)
    subset.add_argument("--all-sites", action="store_true", help="Run every site with reference hosts.")
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=[*browser_search.ENGINES, "archive", "combined", "jina", "jina-pair"],
        default=None,
    )
    parser.add_argument(
        "--models", nargs="+", default=["qwen", "openai:gpt-6-luna", "openai:gpt-6.2-sol"]
    )
    parser.add_argument(
        "--report-only", action="store_true", help="Read the saved configuration and results offline."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--search-only", action="store_true")
    mode.add_argument("--replay", action="store_true", help="Require saved searches, never search live.")
    args = parser.parse_args()
    if args.report_only:
        config = json.loads((args.out / "config.json").read_text())
        rows = [
            json.loads((args.out / f"{source}-{i}.json").read_text())
            for source in config["sources"]
            for i in config["ids"]
        ]
        write_report(args.out, rows, config["sources"], config["models"])
    else:
        saved = args.out / "config.json"
        config = json.loads(saved.read_text()) if saved.exists() else {}
        asyncio.run(
            run(
                args.out,
                list(cases()) if args.all_sites else args.sites or config.get("ids", DEFAULT_IDS),
                args.sources or config.get("sources", ["jina-pair"]),
                args.models,
                args.search_only,
                replay=args.replay,
            )
        )
