"""Export checkpoints for comparison with the frozen benchmark and manual review."""

import csv
import json
from pathlib import Path

from .eval_recovery import ROOT
from .eval_resource_locations import with_menus


def read(path):
    return json.loads(path.read_text())


def attempts():
    with open("outputs/e2e-attempts.csv") as source:
        for row in csv.DictReader(source):
            if row["extracted_ok"] != "False":
                continue
            key = f"{row['site_id']}/{row['index']}-{row['feature']}"
            path = ROOT / "pages" / key
            result = read(path.with_suffix(".json"))
            if result["inputs"]["url"] != row["candidate"]:
                raise ValueError(f"Different source for {key}")
            entry = dict(attempt=key, original_s=row["extraction_s"], seconds=round(result["seconds"], 2),
                         steps=result.get("steps"), ok=result.get("is_successful", result.get("error")),
                         link=result.get("url"))
            for stage in ("judge", "retry"):
                record = {}
                if entry["link"] and entry.get("judge") is not True:
                    record = read(Path(f"{path}-{stage}.json"))
                entry[stage] = record.get("live", record.get("error"))
                entry[stage + "_s"] = round(record["seconds"], 2) if record else None
            yield entry


def locations():
    sites = {s["site_id"]: s for s in read(Path("outputs/e2e-sites.json"))}
    for run in (ROOT.parent / "e2e30", ROOT):
        for path, feature, site, group in with_menus(run / "pages", sites):
            record = read(run / "locations" / path.parent.name / f"{path.stem}-{group}.json")
            if record["inputs"]["site"] != site:
                raise ValueError(f"Different target for {path}")
            yield dict(run=run.name, capture=f"{path.parent.name}/{path.stem}", group=group,
                       target=site["name"], verdict=record.get("verdict", record.get("error")),
                       seconds=round(record["seconds"], 2))


if __name__ == "__main__":
    for name, rows in [("recovery", list(attempts())), ("resource-locations", list(locations()))]:
        with open(f"outputs/{name}.csv", "w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
