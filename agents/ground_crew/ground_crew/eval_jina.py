"""Compare localized Jina queries using cached responses and disjoint launches."""

import argparse
import asyncio
import json
import random
from statistics import mean

from . import jina
from .discovery import host, merge_hits
from .eval import DEFAULT_IDS, OUTPUTS, cases, save
from .eval_scoring import score
from .queries import queries

CACHE = OUTPUTS / "eval" / "jina-validation"
WINNER = "club"  # Frozen after tuning on DEFAULT_IDS, before holdout scoring.
PRIOR = set(DEFAULT_IDS) | {12, 29, 36, 41, 4, 6, 7, 8, 17, 21}


def jina_variants(name: str, country: str) -> dict[str, str]:
    """Anchor all Jina searches on the launch name used in the validation set."""
    name = " ".join(name.split())
    base, club, rules = queries(name, country)
    return {"base": base, "club": club, "rules": rules, "english": f"{name} paragliding"}


async def collect(sites, ids, keys):
    CACHE.mkdir(parents=True, exist_ok=True)
    for i in ids:
        case = sites[i]
        terms = jina_variants(case["name"], case["country"])
        for key in keys:
            q = terms[key]
            if key == "english" and q == terms["base"]:
                continue
            path = CACHE / f"{i}-{key}.json"
            if path.exists():
                row = json.loads(path.read_text())
                if (row["query"], row["country"]) != (q, case["country"]):
                    raise ValueError(f"Stale cache {path}")
                continue
            if (
                key == "base"
                and i in DEFAULT_IDS
                and (old := OUTPUTS / f"eval/jina-pilot/jina-{i}.json").exists()
            ):
                result = json.loads(old.read_text())
                if result["query"] != q or result["country"] != case["country"]:
                    raise ValueError(f"Stale pilot search {old}")
                hits, tokens = result["hits"], result["search_tokens"]
            else:
                hits, tokens = await jina.search(q, case["country"])
                await asyncio.sleep(1)
            save(
                path,
                {
                    "query": q,
                    "country": case["country"],
                    "engine": "jina",
                    "hits": hits,
                    "search_tokens": tokens,
                },
            )
            print(i, key, len(hits), tokens, flush=True)


def holdout(sites):
    """Sample by country without repeating a launch name or known host."""
    rng = random.Random(20261226)
    names = {sites[i]["name"].casefold() for i in PRIOR}
    domains = {host(r["url"]) for i in PRIOR for r in sites[i]["resources"]}
    pools = {}
    for i in sorted(sites.keys() - PRIOR):
        pools.setdefault(sites[i]["country"], []).append(i)
    for pool in pools.values():
        rng.shuffle(pool)
    result = []
    while pools and len(result) < 60:
        countries = sorted(pools)
        rng.shuffle(countries)
        for country in countries:
            pool = pools[country]
            while pool:
                i = pool.pop()
                name = sites[i]["name"].casefold()
                refs = {host(r["url"]) for r in sites[i]["resources"]}
                if name in names or domains & refs:
                    continue
                names.add(name)
                domains.update(refs)
                result.append(i)
                break
            if not pool:
                del pools[country]
            if len(result) == 60:
                break
    return result


EXTRA = [184, 241]  # Only remaining SI and PT launches share pilot hosts.
CANDIDATES = ("club", "rules", "english")


def measure(case, keys):
    terms = jina_variants(case["name"], case["country"])
    attempts = []
    for key in dict.fromkeys("base" if terms[k] == terms["base"] else k for k in keys):
        row = json.loads((CACHE / f"{case['site_id']}-{key}.json").read_text())
        if row["country"] != case["country"] or row["query"] != terms[key]:
            raise ValueError("Stale search result")
        attempts.append(row)
    hits = merge_hits(attempts)
    urls = [h["url"] for h in hits]
    refs = [r["url"] for r in case["resources"]]
    result = score(refs, urls, [])
    result.update(
        covered=int(result["first_rank"] is not None),
        country=case["country"],
        hosts=len(urls),
        matched=len(set(map(host, urls)) & set(map(host, refs))),
        known=len(set(map(host, refs))),
        requests=len(attempts),
    )
    return result


def summarize(sites, ids, keys):
    rows = [measure(sites[i], keys) for i in ids]
    print(
        "+".join(keys),
        len(rows),
        "sites",
        sum(bool(r["matched"]) for r in rows),
        "pairs",
        sum(r["matched"] for r in rows),
        "/",
        sum(r["known"] for r in rows),
        "requests",
        sum(r["requests"] for r in rows),
        *(f"{m}={mean(r[m] for r in rows):.4f}" for m in ["hosts", "recall_at_5", "recall_all"]),
    )
    return rows


def select(sites):
    summarize(sites, DEFAULT_IDS, ["base"])
    scores = {}
    for key in CANDIDATES:
        summarize(sites, DEFAULT_IDS, [key])
        pair = summarize(sites, DEFAULT_IDS, ["base", key])
        scores[key] = tuple(mean(r[m] for r in pair) for m in ("recall_all", "recall_at_5"))
    winner = max(scores, key=scores.get)
    print("Selected", winner)
    return winner


def validate(sites, ids, winner):
    from .paired import paired_interval

    base = summarize(sites, ids, ["base"])
    summarize(sites, ids, [winner])
    pair = summarize(sites, ids, ["base", winner])
    countries = [r["country"] for r in base]
    for metric in ("recall_all", "recall_at_5", "covered"):
        a = [r[metric] for r in base]
        b = [r[metric] for r in pair]
        print(
            metric,
            paired_interval(a, b, countries),
            "wins",
            sum(y > x for x, y in zip(a, b)),
            "losses",
            sum(y < x for x, y in zip(a, b)),
        )
    for c in sorted(set(countries)):
        print(
            c,
            countries.count(c),
            *[
                (
                    sum(bool(r["matched"]) for r in rows if r["country"] == c),
                    round(mean(r["recall_all"] for r in rows if r["country"] == c), 4),
                )
                for rows in (base, pair)
            ],
        )
    for keys in (["base"], ["base", winner]):
        summarize(sites, EXTRA, keys)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["tune", "validate"])
    parser.add_argument(
        "--live", action="store_true", help="Fetch missing searches using shared Jina credits"
    )
    args = parser.parse_args()
    sites = cases()
    if args.phase == "tune":
        if args.live:
            await collect(sites, DEFAULT_IDS, ["base", *CANDIDATES])
        select(sites)
        return
    ids = holdout(sites)
    if args.live:
        await collect(sites, ids + EXTRA, ["base", WINNER])
    validate(sites, ids, WINNER)


if __name__ == "__main__":
    asyncio.run(main())
