"""Replay the stricter resource check without another browser visit."""

import asyncio
import json

from .agent_runner.identity import ResourceLocationJudge
from .eval_direct import ROOT, gaps
from .eval_pipeline import stage


async def replay():
    judge = ResourceLocationJudge(strict=True)
    for site, feature in gaps():
        folder = ROOT / str(site["site_id"]) / feature
        target = {key: site[key] for key in ("name", "country", "aliases")}
        for path in sorted(folder.glob("[123].json")):
            check = json.loads(path.read_text())
            if check.get("live") is not True:
                continue
            snapshot = json.loads(path.with_suffix(".page").read_text())
            image = path.with_suffix(".jpg").read_bytes()

            async def locate():
                verdict = await judge.decide(snapshot, image, feature=feature, **target)
                return {"verdict": verdict}

            await stage(folder / f"{path.stem}-strict.json", locate,
                        captured=snapshot["time"], feature=feature, **target)


if __name__ == "__main__":
    asyncio.run(replay())
