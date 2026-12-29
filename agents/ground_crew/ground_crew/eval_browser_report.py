"""Export a deduplicated review sheet, then score every discovery attempt."""

import argparse
import csv
import json
import sys
from pathlib import Path

from .discovery import host


def urls(row):
    output = row.get("structured_output") or {}
    return sorted({candidate["url"] for candidate in output.get("candidate_websites", [])})


def review_sheet(rows, stream):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["site_id", "url", "label", "evidence"])
    for site_id, url in sorted({(r["site_id"], url) for r in rows for url in urls(r)}):
        writer.writerow([site_id, url, "", ""])


def read_labels(stream):
    labels = {}
    for entry in csv.DictReader(stream):
        key = (int(entry["site_id"]), entry["url"])
        if key in labels or entry["label"] not in ("yes", "no", "unknown"):
            raise ValueError(f"Duplicate or invalid review for {key}")
        labels[key] = entry["label"]
    return labels


def scored(row, labels):
    pages = urls(row)
    decisions = {url: labels[row["site_id"], url] for url in pages}
    useful = {host(url) for url in pages if decisions[url] == "yes"} - {""}
    usage = row.get("usage_stats") or {}
    return {
        "site_id": row["site_id"], "strategy": row["strategy"],
        "completed": row["is_successful"], "error": row.get("error"),
        "review": (row.get("browser_review") or {}).get("success"),
        "wall_s": round(row["seconds"], 2), "steps": row.get("steps"),
        "tokens": usage.get("total_tokens"),
        "known_hosts": len(row["matches"]), "reference_hosts": len(row["matches"]) + len(row["missing"]),
        "exact_urls": len(row["exact_urls"]), "returned": len(pages),
        "useful_hosts": len(useful), "useful_new_hosts": len(useful.intersection(row["other"])),
        "unknown": list(decisions.values()).count("unknown"),
        "urls": " ".join(pages),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--labels", type=Path, help="Omit to generate a blank review CSV")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.results.read_text().splitlines() if line.strip()]
    if args.labels is None:
        review_sheet(rows, sys.stdout)
        return
    with args.labels.open(newline="") as stream:
        labels = read_labels(stream)
    reports = [scored(row, labels) for row in rows]
    if reports:
        writer = csv.DictWriter(sys.stdout, reports[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(reports)


if __name__ == "__main__":
    main()
