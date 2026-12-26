"""Metrics against incomplete historical host references."""

from statistics import mean
from urllib.parse import urlsplit


def host(url):
    try:
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and parts.hostname:
            return parts.hostname.lower().rstrip(".").removeprefix("www.")
    except ValueError:
        pass
    return ""


def score(reference_urls, ranked_urls, picks):
    refs = {host(url) for url in reference_urls}
    if not refs or "" in refs:
        raise ValueError("Missing or invalid reference")
    if any(type(i) is not int or not 1 <= i <= len(ranked_urls) for i in picks):
        raise ValueError("Invalid result index")
    urls = [ranked_urls[i - 1] for i in dict.fromkeys(picks)]
    domains = [host(url) for url in ranked_urls]
    available = refs.intersection(domains)
    found = refs.intersection(map(host, urls))
    return {
        "first_rank": next((i for i, d in enumerate(domains, 1) if d in refs), None),
        "recall_at_5": len(refs.intersection(domains[:5])) / len(refs),
        "recall_at_10": len(refs.intersection(domains[:10])) / len(refs),
        "recall_all": len(available) / len(refs),
        "picked_recall": len(found) / len(refs),
        "available_recall": len(found) / len(available) if available else None,
        "picked_urls": urls,
        "unjudged_urls": [url for url in urls if host(url) not in refs],
    }


def report(rows, sources, models):
    """Use a common denominator even when one provider failed on a site."""

    lines = [
        "# Ground Crew discovery evaluation",
        "",
        "Reference domains come from historical site resources. Other picks need review.",
        "Only sites with a completed shortlist for every model enter the comparison.",
        "",
    ]
    for source in sources:
        group = [r for r in rows if r["source"] == source]
        live = [r for r in group if "hits" in r]
        paired = [r for r in live if all("score" in r["runs"].get(m, {}) for m in models)]
        lines.extend(
            [
                f"## {source}",
                "",
                f"{len(live)}/{len(group)} inputs available. {len(paired)} sites scored across models.",
                "",
            ]
        )
        for row in group:
            if "error" in row:
                lines.append(f"- {row['name']} — {row['error']}")
            for m, result in row["runs"].items():
                if "error" in result:
                    lines.append(f"- {row['name']} ({m}) — {result['error']}")
        if not live:
            lines.append("")
            continue
        if source != "archive":
            ranks = [score(r["reference_urls"], [h["url"] for h in r["hits"]], []) for r in live]
            for k, label in [
                ("recall_at_5", "top 5"),
                ("recall_at_10", "top 10"),
                ("recall_all", "all returned"),
            ]:
                lines.append(f"- Mean reference recall ({label}) {mean(s[k] for s in ranks):.1%}")
            lines.extend(["", "| Site | Results | First reference rank |", "|---|---:|---:|"])
            for row, rank in zip(live, ranks):
                lines.append(
                    f"| {row['name']} | {len(row['hits'])} | {rank['first_rank'] or 'missing'} |"
                )
        else:
            lines.append(
                "Shuffled same-country candidates include the reference sites by construction. This tests selection only."
            )
        if not paired:
            continue
        lines.extend(
            [
                "",
                "| Model | First pick hit | Any hit | Mean recall | Recall of available references | Other picks | Mean seconds |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for m in models:
            runs = [r["runs"][m] for r in paired]
            scores = [run["score"] for run in runs]
            hits = sum(s["picked_recall"] > 0 for s in scores)
            first = sum(
                1 for s in scores if s["picked_urls"] and s["picked_urls"][0] not in s["unjudged_urls"]
            )
            available = [s["available_recall"] for s in scores if s["available_recall"] is not None]
            rate = f"{mean(available):.1%}" if available else "n/a"
            lines.append(
                f"| {m} | {first}/{len(scores)} | {hits}/{len(scores)} | {mean(s['picked_recall'] for s in scores):.1%} "
                f"| {rate} | {sum(len(s['unjudged_urls']) for s in scores)} "
                f"| {mean(r['seconds'] for r in runs):.1f} |"
            )
        lines.extend(["", "| Model | Total tokens | Estimated model cost (USD) |", "|---|---:|---:|"])
        for m in models:
            runs = [r["runs"][m] for r in paired]
            costs = [r.get("cost_usd") for r in runs]
            total = "unknown" if None in costs else f"{sum(costs):.6f}"
            lines.append(f"| {m} | {sum(r.get('tokens', 0) for r in runs):,} | {total} |")
        for r in paired:
            lines.extend(
                [
                    "",
                    f"### {r['name']} ({r['country']})",
                    "",
                    "Reference hosts " + ", ".join(host(u) for u in r["reference_urls"]),
                    "",
                ]
            )
            for m in models:
                s = r["runs"][m]["score"]
                picks = [host(u) + ("?" if u in s["unjudged_urls"] else "") for u in s["picked_urls"]]
                lines.append(f"- {m} — {', '.join(picks) or 'none'}")
        lines.extend(["", "A question mark marks an unjudged host.", ""])
    return "\n".join(lines)
