"""Retry only incomplete extractions from a frozen pipeline report."""

import asyncio
import csv
from pathlib import Path

from .eval_pipeline import check, extract, retry_links, stage

BUDGET = {"max_steps": 100, "timeout": 1700}
ROOT = Path("outputs/eval/recovery")


async def recover(attempts, output):
    for row in attempts:
        if row["extracted_ok"] != "False":
            continue
        folder = output / row["site_id"]
        folder.mkdir(parents=True, exist_ok=True)
        feature = row["feature"]
        url = row["candidate"]
        key = f"{row['index']}-{feature}"
        result = await stage(
            folder / f"{key}.json", lambda: extract(feature, url, limits=BUDGET),
            url=url, **BUDGET,
        )
        if link := result.get("url"):
            path = folder / f"{key}-judge.json"
            await stage(path, lambda: check(path, link, feature), url=link)


if __name__ == "__main__":
    with open("outputs/e2e-attempts.csv") as source:
        asyncio.run(recover(csv.DictReader(source), ROOT / "pages"))
    asyncio.run(retry_links(ROOT / "pages"))
