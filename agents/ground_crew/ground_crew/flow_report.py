"""Summarize paired live-flow results and keep missing or failed runs visible."""

import argparse
import json
from pathlib import Path
from statistics import median

from .eval_flow import FEATURES, outputs
from .flow_metrics import feature_match, investigation_metrics
from .flow_validation import ACCEPTED


def report(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    validation = json.loads((folder / "validation.json").read_text())
    statuses = {url: record["status"] for url, record in validation.items()}
    models = manifest["models"]

    def live(url):
        return statuses.get(url) in ACCEPTED

    if manifest.get("unlimited"):
        budget_notes = [
            "Each task gets one attempt with no evaluation time or step cutoff.",
            "Browser and model operations can still time out.",
            "Independent validation checks the main document response with no navigation deadline.",
        ]
    else:
        budget_notes = [
            f"Each task gets one attempt and {manifest['max_steps']} Browser Use steps.",
            f"The browser budgets are {manifest['timeouts']['investigation']} seconds for investigation",
            f"and {manifest['timeouts']['webcam']} seconds for each feature.",
            "Independent URL validation allows 30 seconds.",
        ]
    groups = {model: {} for model in models}
    lines = [
        "# Ground Crew live browser evaluation",
        "",
        "Both models use the same live URLs and frozen historical inputs. Investigation starts",
        "from the same saved Luna shortlist, with launch name and country as context.",
        "The evaluation reuses saved searches.",
        *budget_notes,
        "Wall time includes preparation, browser startup and judging.",
        "Feature tests start from historical candidate",
        "pages, independently of the investigation outputs.",
        "",
        f"Agents and independent validation used {'headless' if manifest.get('headless', True) else 'headed'} Chromium.",
        "",
        "Known hosts and feature URLs are incomplete historical labels. URL validation checks",
        "reachability. Reachable alternate feature URLs and unfamiliar hosts require review.",
        "",
    ]
    if manifest.get("selection"):
        lines.extend([manifest["selection"] + ".", ""])
    shortlist_access = {}
    investigation_rows = []
    feature_rows = []
    for task in manifest["tasks"]:
        stage = task["stage"]
        for model in models:
            path = outputs(folder, task, model)
            if not path.exists():
                raise ValueError(f"Missing completed run {path}")
            result = json.loads(path.read_text())
            success = result["is_successful"]
            groups[model].setdefault(stage, []).append(result)
            data = result.get("structured_output") if success else {}
            data = data or {}
            timing = round(result["seconds"])
            if stage == "investigation":
                hits = task["search"]["hits"]
                shortlist = [hits[i - 1]["url"] for i in task["picks"]]
                shortlist_access[task["key"]] = shortlist
                metrics = investigation_metrics(
                    task["references"], shortlist, data.get("candidate_websites", []), statuses
                )
                investigation_rows.append((task, model, success, timing, metrics))
            else:
                found = data.get(f"{stage}_url") if data.get("found") else None
                comparable = live(task["source_url"]) and any(map(live, task["references"]))
                match = bool(found and live(found) and feature_match(task["references"], found))
                feature_rows.append((task, model, success, timing, comparable, found, match))

    if investigation_rows:
        links = [url for shortlist in shortlist_access.values() for url in shortlist]
        reachable = sum(live(url) for url in links)
        lines.extend(
            [
                "## Investigation",
                "",
                (
                    f"The independent browser reached {reachable}/{len(links)} shortlisted primary URLs. "
                    "Investigators could also visit deep links."
                ),
                "",
                "| Model | Completed | Launches with validated known host | Known hosts validated / in shortlist | Validated candidates | Unjudged validated hosts | Median wall time |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for model in models:
            rows = [r for r in investigation_rows if r[1] == model]
            scores = [r[4] for r in rows]
            if not rows:
                continue
            expected = sum(s["shortlist_reference_count"] for s in scores)
            recovered = sum(s["known_shortlisted_and_validated"] for s in scores)
            lines.append(
                f"| {model} | {sum(r[2] for r in rows)}/{len(rows)} | "
                f"{sum(s['known_validated'] > 0 for s in scores)}/{len(rows)} | "
                f"{recovered}/{expected} | {sum(s['validated_candidates'] for s in scores)} | "
                f"{sum(s['unjudged_validated'] for s in scores)} | {median(r[3] for r in rows):.0f} s |"
            )
        lines.extend(
            [
                "",
                "| Launch | Country | Model | Status | Candidates | Validated | Known validated / shortlisted known | Seconds |",
                "|---|---|---|---|---:|---:|---:|---:|",
            ]
        )
        for task, model, success, timing, scores in investigation_rows:
            lines.append(
                f"| {task['name']} | {task['country']} | {model} | {'completed' if success else 'failed'} | "
                f"{scores['candidates']} | {scores['validated_candidates']} | "
                f"{scores['known_shortlisted_and_validated']}/{scores['shortlist_reference_count']} | {timing} |"
            )

    lines.extend(
        [
            "",
            "## Feature extraction",
            "",
            "Comparable cases have a reachable source page and at least one reachable historical URL.",
            "Matches require the returned URL to be reachable and to match a historical URL after",
            "normalizing HTTP/HTTPS, www and trailing slash. Other reachable URLs are unjudged here.",
            "",
            "| Feature | Model | Completed | Reachable returns | Historical matches on comparable cases | Median wall time |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for feature in FEATURES:
        for model in models:
            rows = [r for r in feature_rows if r[0]["stage"] == feature and r[1] == model]
            if not rows:
                continue
            comparable = [r for r in rows if r[4]]
            lines.append(
                f"| {feature} | {model} | {sum(r[2] for r in rows)}/{len(rows)} | "
                f"{sum(bool(r[5] and live(r[5])) for r in rows)}/{len(rows)} | "
                f"{sum(r[6] for r in comparable)}/{len(comparable)} | {median(r[3] for r in rows):.0f} s |"
            )
    lines.extend(
        [
            "",
            "| Launch | Feature | Model | Comparable | Output | Status | Seconds |",
            "|---|---|---|---|---|---|---:|",
        ]
    )
    for task, model, success, timing, comparable, found, match in feature_rows:
        status = (
            "match"
            if match
            else statuses.get(found, "unchecked")
            if found
            else ("not found" if success else "failed")
        )
        lines.append(
            f"| {task['name']} | {task['stage']} | {model} | {'yes' if comparable else 'no'} | "
            f"{found or '—'} | {status} | {timing} |"
        )

    lines.extend(
        [
            "",
            "## Reported API usage",
            "",
            "| Stage | Model | Runs with token accounting | Reported tokens | Known cost |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for stage in ("investigation", *FEATURES):
        for model in models:
            rows = groups[model].get(stage, [])
            if not rows:
                continue
            usage = [r["usage_stats"] for r in rows if "usage_stats" in r]
            costs = [r["total_cost"] for r in usage if r.get("total_cost") is not None]
            known = f"${sum(costs):.4f} ({len(costs)}/{len(rows)} runs)" if costs else "—"
            lines.append(
                f"| {stage} | {model} | {len(usage)}/{len(rows)} | "
                f"{sum(u['total_tokens'] for u in usage):,} | {known} |"
            )
    (folder / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
