"""Summarize pipeline results after discovery without feeding saved links to the agents."""

import argparse
import csv
import json
from pathlib import Path

from .eval_pipeline import FEATURES


def read(path):
    return json.loads(path.read_text())


def status(row, field):
    return row.get("error") or row.get(field, "")


def summarize(folder, site, reference, reviews=None):
    if not (folder / "complete").exists():
        raise ValueError(f"Incomplete run for {folder}")
    stages = {p.stem: read(p) for p in folder.glob("*.json")}
    discovery = stages.pop("discovery")
    retries = {k: stages.pop(k) for k in list(stages) if k.endswith("-retry")}
    candidates = (discovery.get("structured_output") or {}).get("candidate_websites", [])
    summary = {
        "site_id": site["site_id"], "name": site["name"], "country": site["country"],
        "discovered": discovery["is_successful"], "candidates": len(candidates),
        "valid": sum(r.get("status") in ("ok", "redirected") for r in stages.values()),
        "matched": sum(r.get("verdict") == "match" for r in stages.values()),
        "discovery_s": round(discovery["seconds"], 2),
        "total_s": round(discovery["seconds"] + sum(r["seconds"] for r in stages.values()), 2),
    }
    details = []
    for feature, (flag, _, _) in FEATURES.items():
        saved = reference.get(f"{feature}_urls") or [reference.get(f"{feature}_url")]
        saved = set(filter(None, saved))
        accepted = ""
        confirmed = ""
        for i, candidate in enumerate(candidates):
            validation = stages.get(f"{i}-validate", {})
            identity = stages.get(f"{i}-identity", {})
            extraction = stages.get(f"{i}-{feature}", {})
            judgment = stages.get(f"{i}-{feature}-judge", {})
            retry = retries.get(f"{i}-{feature}-retry", {})
            review = ""
            if judgment and reviews is not None:
                review = reviews[f"{site['site_id']}/{i}-{feature}"]
            link = extraction.get("url", "")
            if judgment.get("live") is True:
                accepted = link
                if review == "yes":
                    confirmed = link
            details.append({
                "site_id": site["site_id"], "index": i, "feature": feature,
                "candidate": candidate["url"], "flag": candidate["evidence"][flag],
                "validation": validation.get("status") or validation.get("error", ""), "identity": status(identity, "verdict"),
                "extracted_ok": status(extraction, "is_successful"),
                "extraction_s": round(extraction["seconds"], 2) if extraction else "",
                "link": link, "live": status(judgment, "live"),
                "judge_with_capture_s": round(judgment["seconds"], 2) if judgment else "",
                "saved_url": link in saved if link else "", "review": review,
                "retry_live": status(retry, "live"),
                "retry_s": round(retry["seconds"], 2) if retry else "",
            })
        summary[f"{feature}_saved"] = len(saved)
        summary[f"{feature}_accepted"] = accepted
        if reviews is not None:
            summary[f"{feature}_confirmed"] = confirmed
    return summary, details


def export(path, rows):
    with path.open("x", newline="") as stream:
        if rows:
            writer = csv.DictWriter(stream, rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("summary", type=Path)
    parser.add_argument("attempts", type=Path)
    parser.add_argument("--reviews", type=Path, help="Manual first-pass resource and location reviews")
    args = parser.parse_args()
    reviews = None
    if args.reviews:
        reviews = {}
        with args.reviews.open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["attempt"] in reviews or row["usable"] not in ("yes", "no", "unknown"):
                    raise ValueError(f"Invalid review for {row['attempt']}")
                reviews[row["attempt"]] = row["usable"]
    saved = {row["site_id"]: row for row in read(args.reference)}
    summaries, attempts = [], []
    for site in read(args.manifest):
        key = site["site_id"]
        summary, rows = summarize(args.folder / str(key), site, saved[key], reviews)
        summaries.append(summary)
        attempts.extend(rows)
    export(args.summary, summaries)
    export(args.attempts, attempts)


if __name__ == "__main__":
    main()
