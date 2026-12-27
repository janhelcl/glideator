"""Validate saved live-flow URLs once and preserve each observed browser status."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from .discovery import host
from .eval import save
from .eval_flow import outputs
from .validation import BrowserValidator

ACCEPTED = {"ok", "redirected"}


def urls_to_check(folder, manifest):
    urls = set()
    for task in manifest["tasks"]:
        if task["stage"] == "investigation":
            hits = task["search"]["hits"]
            urls.update(hits[i - 1]["url"] for i in task["picks"])
        else:
            urls.update([task["source_url"], *task["references"]])
        for model in manifest["models"]:
            path = outputs(folder, task, model)
            if not path.exists():
                continue
            result = json.loads(path.read_text())
            if not result["is_successful"]:
                continue
            data = result["structured_output"]
            if task["stage"] == "investigation":
                urls.update(candidate["url"] for candidate in data["candidate_websites"])
            elif data["found"]:
                urls.add(data[f"{task['stage']}_url"])
    return sorted(url for url in urls if host(url))


async def validate(folder, jobs=3):
    manifest = json.loads((folder / "manifest.json").read_text())
    path = folder / "validation.json"
    records = json.loads(path.read_text()) if path.exists() else {}
    urls = [url for url in urls_to_check(folder, manifest) if url not in records]

    unlimited = manifest.get("unlimited", False)

    async def check(batch):
        browser = BrowserValidator(
            headless=manifest.get("headless", True),
            timeout_ms=0 if unlimited else 30000,
            wait_until="commit" if unlimited else "domcontentloaded",
        )
        try:
            for url in batch:
                result = await browser.validate_url(url)
                records[url] = asdict(result)
                save(path, records)
                print(result.status.value, url, flush=True)
        finally:
            await browser.close()

    await asyncio.gather(*(check(urls[index::jobs]) for index in range(jobs)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    asyncio.run(validate(parser.parse_args().folder))
