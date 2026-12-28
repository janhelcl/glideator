"""Join direct search checkpoints to references only after inference."""

import csv
from pathlib import Path

from .eval_direct import ROOT, candidates, gaps
from .eval_pipeline_report import read, status


def rows(root, sites, references, reviews):
    for site, feature in sites:
        key = site["site_id"]
        folder = root / str(key) / feature
        search = read(folder / "search.json")
        reference = references.get(key, {})
        saved = reference.get(f"{feature}_urls") or [reference.get(f"{feature}_url")]
        urls = list(candidates(search))
        for rank, url in enumerate(urls or [""], 1):
            check, location, strict = {}, {}, {}
            review, full = {}, {}
            if url:
                check = read(folder / f"{rank}.json")
                if check["inputs"]["url"] != url:
                    raise ValueError(f"Different URL for {folder}/{rank}")
                if check.get("live") is True:
                    location = read(folder / f"{rank}-location.json")
                    strict = read(folder / f"{rank}-strict.json")
                    if location["inputs"]["url"] != url:
                        raise ValueError(f"Location mismatch for {folder}/{rank}")
                elif feature == "webcam" and check.get("live") is False:
                    full = read(folder / f"{rank}-full.json")
                case = f"{key}/{feature}/{rank}"
                if check.get("live") is True or full.get("live") is True or case in reviews:
                    review = reviews[case]
                    captured = read(folder / f"{rank}.page")["time"]
                    if review["url"] != url or review["captured"] != captured:
                        raise ValueError(f"Review mismatch for {folder}/{rank}")
            yield dict(
                site_id=key, name=site["name"], feature=feature,
                search_ok=status(search, "is_successful"), query=search["inputs"]["query"],
                search_s=round(search["seconds"], 2) if rank == 1 else "",
                rank=rank if url else "", url=url, saved=url in saved if url else "",
                live=status(check, "live"), location=status(location, "verdict"),
                strict=status(strict, "verdict"), strict_s=round(strict["seconds"], 2) if strict else "",
                check_s=round(check["seconds"] + location.get("seconds", 0), 2) if url else "",
                full=status(full, "live"), full_s=round(full["seconds"], 2) if full else "",
                usable=review.get("usable", ""), evidence=review.get("evidence", ""),
            )


if __name__ == "__main__":
    references = {s["site_id"]: s for s in read(Path("outputs/site_resources.json"))}
    with open("outputs/direct-review.csv") as source:
        reviews = {r["case"]: r for r in csv.DictReader(source)}
    results = list(rows(ROOT, gaps(), references, reviews))
    with open("outputs/direct-results.csv", "w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=results[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
